from datetime import datetime, timedelta, timezone
from pathlib import Path
from collections import Counter
import logging
import time

from .database import Database
from .filters import preliminary_filter, readme_filter
from .github_client import GitHubClient
from .llm_client import LLMClient
from .models import Repository
from .report_generator import print_analysis, print_summary, render_report, save_report
from .scorer import END_USER_TERMS, FRAMEWORK_TERMS, HEAVY_TERMS, HOT_THRESHOLDS, score_repository
from .sources import SOURCE_GROUPS, SourceCollector, apply_source_score, merge_candidates


TECH_LAYER_TERMS = [
    "token optimizer", "compression layer", "sdk", "framework", "mcp server",
    "backend library", "model training", "fine-tuning", "developer infrastructure",
    "api client", "middleware", "serialization", "runtime", "binding",
]
AI_CODING_TERMS = [
    "deepseek", "coding agent", "terminal assistant", "ai coding", "autonomous coding",
    "code editing", "command line ai", "cli assistant", "coding assistant",
]
MODEL_DEMO_TERMS = [
    "model", "asr", "tts", "speech to text", "speech-to-text", "voice model",
    "audio transcription", "speaker diarization", "colab", "playground",
]
LOCAL_ACTION_TERMS = [
    "run command", "execute command", "shell", "terminal", "read files", "write files",
    "file system", "filesystem", "browser control", "control browser", "edit code",
    "modify code", "code review", "local files", "desktop app",
]


logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")


class RadarAnalyzer:
    def __init__(self, config: dict, root: Path):
        self.config = config
        self.root = root
        self.db = Database(root / "data" / "radar.db")
        self.db.initialize()
        self.github = GitHubClient(config["github"].get("token", ""))
        self.llm = LLMClient(config["llm"])
        self.sources = SourceCollector(config.get("sources", {}), self.github, root)

    def discover(
        self,
        mode: str = "normal",
        use_llm: bool = True,
        force_refresh: bool = False,
        debug_run: bool = False,
        ignore_dedup: bool = False,
    ):
        t0 = time.monotonic()
        debug_run = debug_run or bool(self.config.get("runtime", {}).get("debug_mode", False))
        preset = self.config.get("mode_presets", {}).get(mode, {})
        max_raw = int(preset.get("max_raw_candidates", self.config["github"]["max_raw_candidates"]))
        max_filtered = int(preset.get("max_filtered_candidates", self.config["github"]["max_filtered_candidates"]))
        max_llm = int(preset.get("max_llm_candidates", self.config["github"]["max_llm_candidates"]))
        cache_cfg = self.config.get("cache", {})
        readme_ttl = int(cache_cfg.get("readme_ttl_days", 7))
        llm_ttl = int(cache_cfg.get("llm_ttl_days", 7))
        if not use_llm:
            max_llm = max_filtered
        print(f"模式：{mode} | 原始候选 ≤ {max_raw} | README ≤ {max_filtered} | LLM ≤ {max_llm}{' | 跳过 LLM' if not use_llm else ''}{' | 强制刷新' if force_refresh else ''}{' | 调试运行' if debug_run else ''}{' | 忽略去重' if ignore_dedup else ''}", flush=True)

        print("开始发现项目：正在搜索 GitHub 候选仓库...", flush=True)
        t_search = time.monotonic()
        collected = self.sources.manual_candidates() + self._search_candidates(maximum=max_raw)
        raw = merge_candidates(collected)
        for repo in raw:
            apply_source_score(repo, self.config.get("sources", {}))
        print(f"搜索耗时：{time.monotonic() - t_search:.1f}s", flush=True)
        funnel = {
            "raw": len(collected), "deduped": len(raw), "hard_excluded": 0,
            "readme": 0, "readme_cached": 0, "rule_passed": 0, "llm": 0, "llm_cached": 0,
            "llm_recommended": 0, "llm_not_recommended": 0, "llm_unknown": 0,
            "final_passed": 0, "selected": 0, "fallback": False, "classic_fallback": False,
        }
        exclusion_counts = Counter()
        print(f"搜索完成：获得 {len(raw)} 个去重候选，开始轻量过滤...", flush=True)
        recent = set() if ignore_dedup else self.db.recent_repositories(int(self.config["dedup"]["exclude_recent_days"]))
        recent_unselected = self.db.recent_unselected(int(self.config["dedup"].get("unselected_penalty_days", 7)))
        filtered = []
        for repo in raw:
            repo.recently_unselected = repo.full_name.lower() in recent_unselected
            ok, reason = preliminary_filter(repo, self.config, recent)
            if ok:
                filtered.append(repo)
            else:
                repo.filter_reason = reason
                funnel["hard_excluded"] += 1
                exclusion_counts[reason] += 1

        filtered = self._balance_readme_candidates(filtered, maximum=max_filtered)
        funnel["readme"] = len(filtered)
        print(f"轻量过滤完成：将拉取 {len(filtered)} 个候选的 README...", flush=True)
        t_readme = time.monotonic()
        scored = []
        for index, repo in enumerate(filtered, 1):
            cached = None if force_refresh else self.db.cached_readme(repo.full_name, repo.pushed_at, readme_ttl)
            if cached is not None:
                repo.readme_text = cached
                funnel["readme_cached"] += 1
            else:
                print(f"[README {index}/{len(filtered)}] {repo.full_name}", flush=True)
                repo.readme_text = self.github.get_readme(repo.full_name)
            ok, reason = readme_filter(repo, self.config)
            if not ok:
                repo.filter_reason = reason
                funnel["hard_excluded"] += 1
                exclusion_counts[reason] += 1
                continue
            score_repository(repo, self.config["preferences"])
            min_rule = float(self.config["recommendation"]["min_rule_score"])
            if repo.rule_score >= (min_rule - 5 if repo.popularity_type == "potential" else min_rule):
                scored.append(repo)

        scored.sort(key=lambda r: r.rule_score, reverse=True)
        funnel["rule_passed"] = len(scored)
        candidates = self._select_llm_candidates(scored, max_llm)
        funnel["llm"] = len(candidates)
        print(f"README 耗时：{time.monotonic() - t_readme:.1f}s (缓存命中 {funnel['readme_cached']})", flush=True)
        print(f"规则评分完成：{len(candidates)} 个项目进入 LLM 中文解读{' (已跳过)' if not use_llm else ''}。", flush=True)

        t_llm = time.monotonic()
        if use_llm:
            for index, repo in enumerate(candidates, 1):
                if force_refresh or not self._try_cached_llm(repo, llm_ttl):
                    print(f"[LLM {index}/{len(candidates)}] {repo.full_name}", flush=True)
                    self._apply_llm(repo)
                else:
                    funnel["llm_cached"] += 1
        else:
            for repo in candidates:
                repo.llm_success = False
                repo.llm_recommendation_status = "unknown"
                repo.llm_score = 0
                repo.final_score = round(min(repo.rule_score * 0.65, 65), 1)
                repo.summary_cn = f"（规则评分 {repo.rule_score:.0f} 分）{repo.category}相关项目，启用 LLM 后可生成深度解读。"
                repo.difficulty = "需阅读 README 后判断"
                repo.recommended_action = "看 README"
                repo.detailed_report = ""
                repo.exclusion_reason = ""
        print(f"LLM 耗时：{time.monotonic() - t_llm:.1f}s (缓存命中 {funnel['llm_cached']})", flush=True)

        print("LLM 解读完成：正在执行多样性筛选并生成报告...", flush=True)
        t_report = time.monotonic()
        min_final = float(self.config["recommendation"]["min_final_score"])
        for repo in candidates:
            if repo.llm_recommendation_status == "recommended":
                funnel["llm_recommended"] += 1
            elif repo.llm_recommendation_status == "not_recommended":
                funnel["llm_not_recommended"] += 1
            else:
                funnel["llm_unknown"] += 1
            if repo.final_score >= min_final:
                funnel["final_passed"] += 1
            repo.exclusion_reason = self._formal_exclusion(repo)
        selected, backup = self._select_browse_sections(candidates)
        selected, backup, classic_added = self._ensure_minimum_browse(
            selected, backup, recent, use_llm, force_refresh, llm_ttl
        )
        funnel["classic_fallback"] = bool(classic_added)
        if not selected:
            selected, backup = self._fallback_select(candidates, min_final)
            funnel["fallback"] = bool(selected)
        self._set_selection_reasons(candidates, selected, backup)
        funnel["selected"] = len(selected)
        review_pending = [r for r in candidates if self._is_review_pending(r) and r not in selected and r not in backup]
        for repo in review_pending:
            repo.report_section = "待复核项目"
        self.db.clear_recommendation_flags()
        tracked_repos = []
        for repo in candidates + selected + backup + review_pending:
            if repo not in tracked_repos:
                tracked_repos.append(repo)
        for repo in tracked_repos:
            repo.is_recommended = repo in selected
            self.db.save_repository(repo, update_recommended_at=not debug_run)
        generate_html = bool(self.config.get("reports", {}).get("generate_html", False))
        title, markdown, html = render_report(
            selected,
            [r for r in candidates if r not in selected and r not in backup and r not in review_pending],
            review_pending,
            backup,
            self.llm.available and use_llm,
            diagnostics={
                "candidate_count": len(candidates),
                "exclusion_counts": dict(exclusion_counts),
                "seeds_empty": self.sources.seeds_empty(),
                "source_diagnostics": self.sources.diagnostics_summary(),
                "debug_run": debug_run,
                "ignore_dedup": ignore_dedup,
                "classic_fallback": bool(classic_added),
            },
            analysis_note="已跳过 LLM，仅使用规则筛选" if not use_llm else None,
            generate_html=generate_html,
        )
        paths = save_report(self.root, markdown, html, debug=debug_run)
        self.db.save_report(title, markdown, selected)
        print_summary(selected, paths)
        self._print_funnel(funnel)
        print(f"报告生成耗时：{time.monotonic() - t_report:.1f}s", flush=True)
        print(f"总耗时：{time.monotonic() - t0:.1f}s", flush=True)
        return selected

    def _ensure_minimum_browse(
        self,
        selected: list[Repository],
        backup: list[Repository],
        recent: set[str],
        use_llm: bool,
        force_refresh: bool,
        llm_ttl: int,
    ) -> tuple[list[Repository], list[Repository], list[Repository]]:
        if len(selected) >= 3:
            return selected, backup, []
        needed = min(2, 3 - len(selected))
        classics = self.sources.classic_candidates(recent)
        added = []
        for repo in classics:
            if len(added) >= needed:
                break
            apply_source_score(repo, self.config.get("sources", {}))
            repo.readme_text = self.github.get_readme(repo.full_name)
            ok, _ = readme_filter(repo, self.config)
            if not ok:
                continue
            score_repository(repo, self.config["preferences"])
            if use_llm:
                if force_refresh or not self._try_cached_llm(repo, llm_ttl):
                    self._apply_llm(repo)
            else:
                repo.llm_success = False
            if not repo.llm_success or self._formal_exclusion(repo):
                continue
            repo.report_section = "经典补课"
            repo.recommended_action = repo.recommended_action or "看 README"
            repo.risk_note = (repo.risk_note.strip() + " 经典补课，不是今日新发现。").strip()
            added.append(repo)
        selected.extend(added)
        return selected, backup, added

    def analyze_url(self, url: str, save: bool = True) -> Repository:
        owner, name = self.github.parse_repo_url(url)
        repo = self.github.get_repository(owner, name)
        if not repo:
            raise ValueError("无法获取该仓库，请检查 URL、网络或 GitHub API 限流状态")
        repo.readme_text = self.github.get_readme(repo.full_name)
        ok, reason = preliminary_filter(repo, self.config, set())
        if ok:
            ok, reason = readme_filter(repo, self.config)
        if not ok:
            repo.filter_reason = reason
            print(f"风险/排除提示：{reason}")
        apply_source_score(repo, self.config.get("sources", {}))
        score_repository(repo, self.config["preferences"])
        self._apply_llm(repo)
        min_final = float(self.config["recommendation"]["min_final_score"])
        repo.exclusion_reason = self._formal_exclusion(repo) if ok else reason
        repo.is_recommended = ok and not repo.exclusion_reason
        if save:
            self.db.save_repository(repo)
        print_analysis(repo, self.llm.available)
        return repo

    def _balance_readme_candidates(self, repos: list[Repository], maximum: int | None = None) -> list[Repository]:
        if maximum is None:
            maximum = int(self.config["github"]["max_filtered_candidates"])
        ordered = sorted(
            repos,
            key=lambda r: (
                bool(self._source_groups(r).intersection({"product_directory", "launch_community", "curated_list"})),
                any(source != "github_search" for source in r.source_names),
                r.source_score,
                r.popularity_type == "potential",
                r.pushed_at,
            ),
            reverse=True,
        )
        finance_pool = [
            repo for repo in ordered
            if "finance_repos" in repo.source_names
        ][:min(4, maximum)]
        priority_pool = finance_pool + [
            repo for repo in ordered
            if repo not in finance_pool
            and self._source_groups(repo).intersection({"product_directory", "launch_community", "curated_list"})
        ][:max(3, maximum // 3)]
        trend_limit = max(1, int(maximum * 0.6))
        trend_pool = [
            repo for repo in ordered
            if repo not in priority_pool and self._source_groups(repo).intersection({"code_hosting", "trend"})
        ][:trend_limit]
        other_pool = [repo for repo in ordered if repo not in priority_pool and repo not in trend_pool]
        mixed = priority_pool + trend_pool + other_pool
        if len(mixed) >= maximum:
            return mixed[:maximum]
        classic_reserve = min(6, maximum // 4)
        classic = sorted(
            (repo for repo in repos if repo.popularity_type == "hot" and repo.source_names == ["github_search"]),
            key=lambda repo: repo.stars,
            reverse=True,
        )[:classic_reserve]
        fresh = [repo for repo in mixed if repo not in classic][:(maximum - len(classic))]
        return fresh + classic

    @staticmethod
    def _select_llm_candidates(scored: list[Repository], maximum: int) -> list[Repository]:
        selected = []

        def add(pool, limit):
            for repo in pool:
                if len(selected) >= maximum or sum(1 for r in selected if r in pool) >= limit:
                    break
                if repo not in selected:
                    selected.append(repo)

        product_directory = [repo for repo in scored if "product_directory" in RadarAnalyzer._source_groups(repo)]
        launch_community = [repo for repo in scored if "launch_community" in RadarAnalyzer._source_groups(repo)]
        curated_list = [repo for repo in scored if "curated_list" in RadarAnalyzer._source_groups(repo)]
        finance_tools = [repo for repo in scored if repo.project_shape == "finance_tool" or "finance_repos" in repo.source_names]
        openalternative = [repo for repo in scored if "openalternative" in repo.source_names]
        product_like = [
            repo for repo in scored
            if repo.project_shape in {"product_tool", "browser_extension", "desktop_app", "web_app", "content_tool", "finance_tool"}
        ]
        fresh_sources = [
            repo for repo in scored
            if {"trendshift", "hackernews_showhn", "github_trending"}.intersection(repo.source_names)
        ]
        add(product_directory, min(3, maximum))
        add(launch_community, min(2, maximum))
        add(curated_list, min(2, maximum))
        add(finance_tools, min(2, maximum))
        add(openalternative, min(3, maximum))
        add(product_like, min(4, maximum))
        add(fresh_sources, min(3, maximum))
        for repo in scored:
            if len(selected) >= maximum:
                break
            if repo not in selected:
                selected.append(repo)
        return selected

    def _search_candidates(self, maximum: int | None = None) -> list[Repository]:
        if not self.config.get("sources", {}).get("github_search", {}).get("enabled", True):
            print("GitHub Search 来源已禁用，跳过 API 搜索。", flush=True)
            return []
        if maximum is None:
            maximum = int(self.config["github"]["max_raw_candidates"])
        cutoff = (datetime.now(timezone.utc) - timedelta(days=180)).date().isoformat()
        unique: dict[str, Repository] = {}
        preferences = self.config["preferences"]
        max_keywords = int(self.config["github"].get("max_search_keywords_per_category", 5))
        total_queries = sum(min(len(p["keywords"]), max_keywords) * 2 for p in preferences)
        per_page = min(int(self.config["github"]["per_page"]), max(2, maximum // max(1, total_queries)))
        search_delay = float(self.config["github"].get("search_delay_seconds", 0))
        wait_on_limit = bool(self.config["github"].get("search_wait_on_limit", True))
        max_retries = int(self.config["github"].get("search_max_retries", 5))
        query_index = 0
        for pref in preferences:
            keywords = pref["keywords"][:max_keywords]
            for keyword in keywords:
                for sort, source in (("stars", "potential"), ("stars", "hot")):
                    threshold = HOT_THRESHOLDS.get(pref["name"], 500)
                    star_filter = f"stars:30..{threshold - 1}" if source == "potential" else f"stars:>={threshold}"
                    query = f'"{keyword}" in:name,description pushed:>={cutoff} {star_filter}'
                    query_index += 1
                    print(f"[搜索 {query_index}/{total_queries}] {pref['name']} / {keyword} / {source} (已收集 {len(unique)})", flush=True)
                    try:
                        repos = self.github.search(query, sort, per_page, source, wait_on_limit=wait_on_limit, max_retries=max_retries)
                    except RuntimeError as exc:
                        print(f"GitHub 搜索暂时无法继续：{exc}。已完成 {query_index - 1}/{total_queries} 个查询，继续使用已完成结果。", flush=True)
                        continue
                    for repo in repos:
                        key = repo.full_name.lower()
                        if key not in unique:
                            unique[key] = repo
                        if len(unique) >= maximum:
                            return list(unique.values())
                    if search_delay > 0 and query_index < total_queries:
                        time.sleep(search_delay)
        return list(unique.values())

    def _apply_llm(self, repo: Repository):
        result = self.llm.analyze(repo)
        for key in (
            "summary_cn", "innovation_point", "inspiration", "adaptation_idea", "personal_value",
            "suitable_reason", "overinvest_reason", "difficulty", "risk_note", "recommended_action",
        ):
            setattr(repo, key, str(result.get(key, "")))
        repo.detailed_report = str(result.get("detailed_report", ""))
        repo.quick_judgment = str(result.get("quick_judgment", ""))
        repo.llm_score = self._safe_float(result.get("llm_score"), 0.0)
        repo.llm_recommendation_status = str(result.get("recommendation_status", "unknown"))
        repo.llm_recommended = repo.llm_recommendation_status == "recommended"
        repo.llm_success = bool(self.llm.available and repo.llm_score > 0)
        if repo.llm_success:
            repo.final_score = round(repo.rule_score * 0.6 + repo.llm_score * 0.4, 1)
        else:
            repo.final_score = round(min(repo.rule_score * 0.65, 65), 1)
        self._calibrate_action(repo)

    def _try_cached_llm(self, repo: Repository, ttl_days: int) -> bool:
        cached = self.db.cached_llm(repo.full_name, repo.pushed_at, ttl_days)
        if not cached:
            return False
        for key in (
            "summary_cn", "innovation_point", "inspiration", "adaptation_idea", "personal_value",
            "suitable_reason", "overinvest_reason", "difficulty", "risk_note", "recommended_action",
        ):
            setattr(repo, key, str(cached.get(key, "")))
        repo.detailed_report = str(cached.get("detailed_report", ""))
        repo.quick_judgment = str(cached.get("quick_judgment", ""))
        repo.llm_score = RadarAnalyzer._safe_float(cached.get("llm_score"), 0.0)
        repo.llm_recommendation_status = str(cached.get("llm_recommendation_status") or "unknown")
        repo.llm_recommended = repo.llm_recommendation_status == "recommended"
        repo.llm_success = bool(cached.get("llm_success")) and bool(repo.llm_score > 0)
        if repo.llm_success:
            repo.final_score = round(repo.rule_score * 0.6 + repo.llm_score * 0.4, 1)
        else:
            repo.final_score = round(min(repo.rule_score * 0.65, 65), 1)
        self._calibrate_action(repo)
        return True

    def _calibrate_action(self, repo: Repository):
        text = " ".join([repo.full_name, repo.description, " ".join(repo.topics), repo.readme_text]).lower()
        framework_hits = sum(term in text for term in FRAMEWORK_TERMS)
        heavy_hits = sum(term in text for term in HEAVY_TERMS)
        end_user = any(term in text for term in END_USER_TERMS)
        light_experience = bool(repo.homepage and end_user and heavy_hits < 2)
        is_ai_coding = repo.category == "AI Agent 与工作流工具 / AI 编码助手" or any(term in text for term in AI_CODING_TERMS)
        touches_local_system = any(term in text for term in LOCAL_ACTION_TERMS)
        is_model_demo = repo.category == "AI 学习与知识管理 / 语音转写与音频处理工具" or (
            any(term in text for term in MODEL_DEMO_TERMS) and bool(repo.homepage or "demo" in text or "colab" in text)
        )

        if "暂不投入" in repo.recommended_action:
            repo.recommended_action = "轻量浏览"
        if repo.llm_recommendation_status == "not_recommended":
            repo.recommended_action = "暂不推荐"
        elif repo.full_name.lower() == "screenpipe/screenpipe":
            repo.recommended_action = "谨慎体验桌面应用，先限制录制范围"
            warning = "桌面录制类工具会接触屏幕、音频和本地活动，建议先限制录制范围，避开密码、聊天、交易和重要项目目录。"
            if warning not in repo.risk_note:
                repo.risk_note = (repo.risk_note.strip() + " " + warning).strip()
        elif is_model_demo:
            repo.recommended_action = "体验在线 Demo，不建议本地部署"
            warning = "本地部署成本高，普通用户优先体验在线 Demo 或 Colab。"
            if warning not in repo.risk_note:
                repo.risk_note = (repo.risk_note.strip() + " " + warning).strip()
        elif is_ai_coding or touches_local_system:
            repo.recommended_action = "看 README 后在测试目录体验"
            warning = "不要直接在重要项目目录运行，建议先新建测试文件夹，避免误改代码或泄露 API Key。"
            if warning not in repo.risk_note:
                repo.risk_note = (repo.risk_note.strip() + " " + warning).strip()
        elif not repo.llm_success:
            pass
        elif repo.category == "股票投资与信息分析" or repo.project_shape == "finance_tool":
            if repo.recommended_action == "立即体验":
                repo.recommended_action = "看 README"
            if repo.recommended_action not in {"看 README", "轻量浏览", "收藏观察", "只学习想法", "体验 Demo", "暂不推荐"}:
                repo.recommended_action = "看 README"
            disclaimer = "本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"
            if disclaimer not in repo.risk_note:
                repo.risk_note = (repo.risk_note.strip() + " " + disclaimer).strip()
        elif repo.popularity_type == "potential" and repo.recommended_action not in {"立即体验", "看 README", "只学习想法"}:
            repo.recommended_action = "收藏观察"
        elif repo.recommended_action == "立即体验" and not light_experience:
            repo.recommended_action = "看 README"

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        try:
            if value in (None, ""):
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _is_focus_worthy(repo: Repository) -> bool:
        """Focus section requires 2+ of 5 end-user-friendly criteria.
        Tech-layer projects (SDK/framework/optimizer/infrastructure) are hard-blocked
        unless they have BOTH a homepage AND end-user-facing signals."""
        text = " ".join([repo.full_name, repo.description, " ".join(repo.topics), repo.readme_text]).lower()
        is_tech_layer = any(term in text for term in TECH_LAYER_TERMS)
        is_ai_coding = repo.category == "AI Agent 与工作流工具 / AI 编码助手"
        has_end_user = any(term in text for term in END_USER_TERMS)
        if is_tech_layer and not is_ai_coding:
            if not (repo.homepage and has_end_user):
                return False
        criteria = 0
        if repo.homepage or repo.has_demo or has_end_user:
            criteria += 1
        if repo.difficulty in {"低", "中低", "极低"}:
            criteria += 1
        if repo.adaptation_idea.strip() and "无关" not in repo.adaptation_idea:
            criteria += 1
        if not is_tech_layer:
            criteria += 1
        if len(repo.summary_cn) > 20 and "框架" not in repo.summary_cn and "库" not in repo.summary_cn:
            criteria += 1
        return criteria >= 2

    @staticmethod
    def _is_backup_candidate(repo: Repository) -> bool:
        """High-score repos excluded only by quota, not by quality."""
        return (
            repo.final_score >= 50
            and repo.llm_success
            and repo.llm_recommendation_status != "not_recommended"
            and repo.recommended_action != "暂不推荐"
            and repo.category not in {"其他", "技术库 / 其他"}
            and (repo.source_score >= 5 or repo.final_score >= 60)
        )

    def _select_browse_sections(self, repos: list[Repository]) -> tuple[list[Repository], list[Repository]]:
        settings = self.config["recommendation"]
        maximum = min(int(settings["max_projects"]), int(settings.get("report_browse_limit", 6)))
        focus_limit = int(settings.get("focus_limit", 3))
        inspiration_limit = int(settings.get("inspiration_limit", 5))
        classic_limit = int(settings.get("classic_limit", 2))
        allowed = [repo for repo in repos if not self._formal_exclusion(repo)]
        finance_limit = int(settings.get("finance_limit", 2))
        finance = sorted(
            (repo for repo in allowed if self._is_finance_info_tool(repo)),
            key=lambda r: (r.source_score, r.final_score),
            reverse=True,
        )[:finance_limit]
        allowed_non_finance = [repo for repo in allowed if repo not in finance]
        focus_pool = sorted(
            (
                repo for repo in allowed_non_finance
                if repo.final_score >= 75
                and repo.llm_success
                and repo.llm_score >= 75
                and repo.recommended_action not in {"暂不推荐", "轻量浏览"}
                and repo.llm_recommendation_status != "not_recommended"
                and repo.project_shape != "infra_library"
            ),
            key=lambda r: (self._focus_shape_priority(r), r.final_score), reverse=True,
        )
        has_product_like_focus = any(self._is_product_like_shape(repo) and self._is_focus_worthy(repo) for repo in focus_pool)
        focus = []
        shape_counts = Counter()
        for repo in focus_pool:
            if not self._is_focus_worthy(repo):
                continue
            if repo.project_shape == "ai_capability" and has_product_like_focus:
                continue
            if repo.project_shape == "ai_capability" and shape_counts["ai_capability"] >= 1:
                continue
            if repo.project_shape == "developer_tool" and shape_counts["developer_tool"] >= 1:
                continue
            focus.append(repo)
            shape_counts[repo.project_shape] += 1
            if len(focus) >= focus_limit:
                break
        if len(focus) >= 3 and not any(self._is_product_like_shape(repo) for repo in focus):
            product_like = next((repo for repo in focus_pool if self._is_product_like_shape(repo) and self._is_focus_worthy(repo)), None)
            if product_like and product_like not in focus:
                replace_index = next((idx for idx, repo in enumerate(focus) if repo.project_shape in {"ai_capability", "developer_tool"}), len(focus) - 1)
                focus[replace_index] = product_like
        coding_focus = 0
        adjusted_focus = []
        demoted_for_diversity = []
        for repo in focus:
            if self._is_ai_coding_category(repo):
                coding_focus += 1
                if coding_focus > 2:
                    demoted_for_diversity.append(repo)
                    continue
            adjusted_focus.append(repo)
        focus = adjusted_focus
        demoted = [r for r in focus_pool if not self._is_focus_worthy(r)]
        remaining = [repo for repo in allowed_non_finance if repo not in focus]
        inspiration = sorted(
            (repo for repo in remaining if self._is_inspiration_browse(repo)),
            key=lambda r: (
                r.llm_success,
                self._is_product_like_shape(r),
                "openalternative" in r.source_names,
                r.category != "其他",
                r.source_score,
                r.final_score,
            ),
            reverse=True,
        )[:inspiration_limit]
        for repo in demoted_for_diversity:
            if repo not in inspiration:
                inspiration.append(repo)
        inspiration = inspiration[:inspiration_limit]
        remaining = [repo for repo in remaining if repo not in inspiration]
        classic = sorted(
            (repo for repo in remaining if self._is_classic(repo)),
            key=lambda r: (self._is_product_like_shape(r), r.project_shape == "ai_capability", r.final_score), reverse=True,
        )[:classic_limit]
        inspiration_slots = max(0, maximum - len(focus) - len(finance) - len(classic))
        inspiration = inspiration[:inspiration_slots]
        selected = (focus + inspiration + finance + classic)[:maximum]
        selected = self._ensure_source_group_mix(selected, allowed, maximum)
        for repo in focus:
            if repo in selected:
                repo.report_section = "今日重点推荐"
        for repo in inspiration:
            if repo not in selected:
                continue
            repo.report_section = "轻量浏览灵感"
            if repo.recommended_action not in {"立即体验", "看 README", "收藏观察", "只学习想法", "体验在线 Demo，不建议本地部署", "看 README 后在测试目录体验", "谨慎体验桌面应用，先限制录制范围"}:
                repo.recommended_action = "轻量浏览"
        for repo in finance:
            if repo not in selected:
                continue
            repo.report_section = "股票投资信息观察"
            if repo.recommended_action not in {"看 README", "轻量浏览", "收藏观察", "只学习想法", "体验 Demo"}:
                repo.recommended_action = "看 README"
            disclaimer = "本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"
            if disclaimer not in repo.risk_note:
                repo.risk_note = (repo.risk_note.strip() + " " + disclaimer).strip()
        for repo in classic:
            if repo in selected:
                repo.report_section = "经典补课"
        for repo in selected:
            if not repo.report_section:
                repo.report_section = "轻量浏览灵感" if self._source_groups(repo).intersection({"product_directory", "launch_community", "curated_list"}) else "经典补课"
        backup = [
            r for r in repos
            if r not in selected
            and self._is_backup_candidate(r)
            and not self._formal_exclusion(r)
        ]
        backup.sort(key=lambda r: r.final_score, reverse=True)
        for repo in backup:
            repo.report_section = "候补可看"
        return selected, backup

    def _ensure_source_group_mix(self, selected: list[Repository], allowed: list[Repository], maximum: int) -> list[Repository]:
        result = list(selected)

        def has_group(groups: set[str]) -> bool:
            return any(self._source_groups(repo).intersection(groups) for repo in result)

        def best_candidate(groups: set[str]) -> Repository | None:
            candidates = [
                repo for repo in allowed
                if repo not in result
                and self._source_groups(repo).intersection(groups)
                and repo.llm_success
                and repo.llm_recommendation_status != "not_recommended"
                and repo.final_score >= 60
                and repo.project_shape != "infra_library"
            ]
            candidates.sort(key=lambda repo: (self._is_product_like_shape(repo), repo.source_score, repo.final_score), reverse=True)
            return candidates[0] if candidates else None

        def add_or_replace(repo: Repository | None):
            if repo is None:
                return
            if len(result) < maximum:
                result.append(repo)
                return
            replace_index = next(
                (
                    index for index, current in enumerate(result)
                    if current.project_shape in {"ai_capability", "developer_tool"} or self._source_groups(current).intersection({"code_hosting", "trend"})
                ),
                len(result) - 1,
            )
            result[replace_index] = repo

        if not has_group({"product_directory"}):
            add_or_replace(best_candidate({"product_directory"}))
        if not has_group({"launch_community", "curated_list"}):
            add_or_replace(best_candidate({"launch_community", "curated_list"}))
        return result[:maximum]

    @staticmethod
    def _is_product_like_shape(repo: Repository) -> bool:
        return repo.project_shape in {"product_tool", "browser_extension", "desktop_app", "web_app", "content_tool", "finance_tool"}

    @staticmethod
    def _is_finance_info_tool(repo: Repository) -> bool:
        return (
            repo.final_score >= 50
            and repo.llm_success
            and repo.llm_recommendation_status != "not_recommended"
            and repo.project_shape == "finance_tool"
            and repo.category == "股票投资与信息分析"
            and repo.recommended_action != "暂不推荐"
        )

    @staticmethod
    def _source_groups(repo: Repository) -> set[str]:
        groups = {SOURCE_GROUPS.get(source, "") for source in (repo.source_names or [repo.source_type])}
        if repo.source_group:
            groups.add(repo.source_group)
        return {group for group in groups if group}

    @staticmethod
    def _focus_shape_priority(repo: Repository) -> int:
        priorities = {
            "desktop_app": 80,
            "product_tool": 75,
            "web_app": 70,
            "content_tool": 68,
            "browser_extension": 66,
            "finance_tool": 64,
            "developer_tool": 35,
            "ai_capability": 25,
            "infra_library": 0,
        }
        return priorities.get(repo.project_shape, 30)

    @staticmethod
    def _is_ai_coding_category(repo: Repository) -> bool:
        return repo.category.startswith("AI Agent 与工作流工具 / AI 编码助手")

    @staticmethod
    def _formal_exclusion(repo: Repository) -> str:
        if repo.llm_recommendation_status == "not_recommended" or repo.recommended_action == "暂不推荐":
            return "LLM 明确不推荐"
        if not repo.llm_success:
            return "LLM 调用失败，深度解读不可用"
        if repo.category in {"其他", "技术库 / 其他"}:
            return "类型偏技术库/其他，与用户偏好弱相关"
        return ""

    @staticmethod
    def _is_inspiration_browse(repo: Repository) -> bool:
        inspiration_sources = {"trendshift", "openalternative", "hackernews_showhn"}
        product_signal = bool(repo.innovation_point.strip() or repo.adaptation_idea.strip() or repo.homepage or repo.has_demo)
        llm_qualified = repo.llm_success and repo.llm_recommendation_status != "not_recommended"
        exception = (
            not repo.llm_success
            and repo.rule_score >= 75
            and repo.final_score >= 70
            and bool(inspiration_sources.intersection(repo.source_names))
        )
        if exception:
            return True
        if not llm_qualified:
            return False
        if repo.full_name.lower() == "paddlepaddle/paddleocr":
            return False
        threshold = repo.final_score >= 55 or (repo.source_score >= 8 and repo.rule_score >= 55)
        fresh_or_sourced = (
            repo.popularity_type == "potential"
            or repo.freshness_score >= 8
            or repo.source_score >= 8
            or bool(inspiration_sources.intersection(repo.source_names))
        )
        if repo.project_shape == "infra_library":
            return False
        return threshold and product_signal and (fresh_or_sourced or repo.project_shape in {"ai_capability", "developer_tool"})

    @staticmethod
    def _is_classic(repo: Repository) -> bool:
        return (
            repo.final_score >= 60
            and repo.llm_success
            and repo.llm_recommendation_status != "not_recommended"
            and (
                (repo.popularity_type == "hot" and repo.freshness_score < 8)
                or repo.full_name.lower() == "paddlepaddle/paddleocr"
                or ("classic" in repo.source_names)
            )
        )

    @staticmethod
    def _is_daily_new(repo: Repository) -> bool:
        try:
            created = datetime.fromisoformat(repo.created_at.replace("Z", "+00:00"))
            recent_created = (datetime.now(timezone.utc) - created).days <= 180
        except ValueError:
            recent_created = False
        return (
            repo.popularity_type == "potential"
            or repo.freshness_score >= 8
            or repo.source_score >= 8
            or recent_created
            or any(source != "github_search" for source in repo.source_names)
        )

    @staticmethod
    def _is_review_pending(repo: Repository) -> bool:
        """Projects that need re-evaluation: LLM failed but source is valuable."""
        if repo.llm_success:
            return False
        if repo.exclusion_reason:
            return True
        inspiration_sources = {"trendshift", "openalternative", "hackernews_showhn"}
        return repo.source_score >= 8 or bool(inspiration_sources.intersection(repo.source_names)) or repo.rule_score >= 70

    @staticmethod
    def _fallback_select(candidates: list[Repository], min_final: float) -> tuple[list[Repository], list[Repository]]:
        fallback = [
            repo for repo in candidates
            if repo.final_score >= 60
            and repo.llm_success
            and repo.recommended_action != "暂不推荐"
            and repo.llm_recommendation_status != "not_recommended"
        ]
        selected = sorted(fallback, key=lambda r: (r.source_score, r.final_score), reverse=True)[:3]
        for repo in selected:
            repo.is_fallback_recommendation = True
            repo.exclusion_reason = ""
            repo.report_section = "轻量浏览灵感"
        return selected, []

    @staticmethod
    def _set_selection_reasons(candidates: list[Repository], selected: list[Repository], backup: list[Repository]):
        selected_names = {repo.full_name for repo in selected}
        backup_names = {repo.full_name for repo in backup}
        focus_count = sum(repo.report_section == "今日重点推荐" for repo in selected)
        inspiration_count = sum(repo.report_section == "轻量浏览灵感" for repo in selected)
        classic_count = sum(repo.report_section == "经典补课" for repo in selected)
        for repo in candidates:
            if repo.full_name in selected_names or repo.full_name in backup_names or repo.exclusion_reason:
                continue
            if not repo.llm_success:
                repo.exclusion_reason = "LLM 调用失败，深度解读不可用"
            elif repo.llm_recommendation_status == "not_recommended":
                repo.exclusion_reason = "LLM 明确不推荐"
            elif repo.category in {"其他", "技术库 / 其他"} and not repo.innovation_point.strip():
                repo.exclusion_reason = "类型偏技术库/其他，缺少对用户的产品启发"
            elif repo.recently_unselected:
                repo.exclusion_reason = "最近 7 天已观察过，暂不重复推荐"
            elif repo.final_score < 60 and repo.source_score < 8:
                repo.exclusion_reason = "最终评分不足，且来源可信度偏低"
            elif not (repo.innovation_point.strip() or repo.adaptation_idea.strip() or repo.homepage or repo.has_demo):
                repo.exclusion_reason = "缺少明确创意点、产品形态或 Demo"
            elif focus_count >= 3 and repo.final_score >= 75:
                repo.exclusion_reason = "重点推荐名额已满，已进入候补可看区"
            elif inspiration_count >= 5 and RadarAnalyzer._is_inspiration_browse(repo):
                repo.exclusion_reason = "轻量浏览名额已满"
            elif classic_count >= 2 and RadarAnalyzer._is_classic(repo):
                repo.exclusion_reason = "经典补课名额已满"
            else:
                repo.exclusion_reason = "分数不足，可作为后续候选观察"
        for repo in backup:
            if not repo.exclusion_reason:
                repo.exclusion_reason = "高分项目，因名额限制进入候补"

    @staticmethod
    def _print_funnel(funnel: dict):
        print("推荐漏斗统计：")
        labels = (
            ("原始候选数量", "raw"), ("去重后数量", "deduped"), ("硬排除数量", "hard_excluded"),
            ("拉取 README 数量", "readme"), ("规则评分通过数量", "rule_passed"), ("进入 LLM 数量", "llm"),
            ("LLM 明确推荐数量", "llm_recommended"), ("LLM 明确不推荐数量", "llm_not_recommended"),
            ("LLM 解析失败数量", "llm_unknown"), ("final_score >= min_final_score 数量", "final_passed"),
            ("最终推荐数量", "selected"),
        )
        for label, key in labels:
            print(f"- {label}：{funnel[key]}")
        print(f"- fallback 是否触发：{'是' if funnel['fallback'] else '否'}")
        print(f"- 经典补课兜底是否触发：{'是' if funnel.get('classic_fallback') else '否'}")
