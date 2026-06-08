from datetime import datetime
from html import escape
from pathlib import Path
import re
import json
import os

from .models import Repository
from .sources import SOURCE_GROUPS, source_labels

DETAIL_SECTIONS = [
    ("这个项目到底是什么？", "what_is_it"),
    ("它解决了什么痛点？", "pain_point"),
    ("举一个你能理解的使用场景", "use_case"),
    ("它大概怎么工作？", "how_it_works"),
    ("普通人能不能直接用？", "can_normal_people_use"),
    ("它对你有什么意义？", "personal_meaning"),
    ("可以怎么改造成你的工具？", "transformation_ideas"),
    ("头脑风暴：这个项目还能启发出什么应用？", "brainstorming"),
    ("不适合投入太多的原因", "overinvest_warning"),
    ("风险与注意事项", "risks"),
    ("我的建议", "my_recommendation"),
    ("三句话总结", "three_sentence_summary"),
]
PROJECT_SHAPE_LABELS = {
    "product_tool": "产品型工具",
    "browser_extension": "浏览器插件",
    "desktop_app": "桌面应用",
    "web_app": "Web 应用",
    "ai_capability": "AI 能力组件",
    "developer_tool": "开发者工具",
    "infra_library": "基础设施 / 技术库",
    "content_tool": "信息聚合 / 阅读 / 摘要工具",
    "finance_tool": "投资信息分析工具",
}


def _e(value) -> str:
    return escape(str(value or ""))


def _shape_label(repo: Repository) -> str:
    return PROJECT_SHAPE_LABELS.get(repo.project_shape, repo.project_shape or "未识别")


def _source_group_labels(repo: Repository) -> str:
    groups = []
    for source in repo.source_names or [repo.source_type]:
        group = SOURCE_GROUPS.get(source, "")
        if group and group not in groups:
            groups.append(group)
    if repo.source_group and repo.source_group not in groups:
        groups.append(repo.source_group)
    return "、".join(groups) or "未标记"


def render_report(
    repos: list[Repository],
    omitted: list[Repository],
    review_pending: list[Repository],
    backup: list[Repository],
    llm_used: bool,
    diagnostics: dict | None = None,
    analysis_note: str | None = None,
    generate_html: bool = False,
) -> tuple[str, str, str | None]:
    now = datetime.now()
    title = f"GitHub 灵感雷达日报 - {now:%Y-%m-%d %H:%M}"
    hot = sum(r.popularity_type == "hot" for r in repos)
    categories = sorted({r.category for r in repos})
    category_text = "、".join(categories) or "无"
    llm_note = analysis_note or ("已启用 DeepSeek 中文深度解读" if llm_used else "未配置 LLM，仅使用规则筛选")

    markdown = _render_markdown(title, repos, omitted, review_pending, backup, hot, category_text, llm_note, diagnostics or {})
    html = _render_html(title, now, repos, omitted, review_pending, backup, hot, categories, llm_used) if generate_html else None
    return title, markdown, html


def _render_markdown(title, repos, omitted, review_pending, backup, hot, category_text, llm_note, diagnostics) -> str:
    focus = [repo for repo in repos if repo.report_section == "今日重点推荐"]
    inspiration = [repo for repo in repos if repo.report_section == "轻量浏览灵感"]
    finance = [repo for repo in repos if repo.report_section == "股票投资信息观察"]
    classic = [repo for repo in repos if repo.report_section == "经典补课"]
    lines = [
        f"# {title}", "", "## 今日概览", "",
        f"- 推荐项目数量：{len(repos)}",
        f"- 热门项目数量：{hot}",
        f"- 潜力项目数量：{len(repos) - hot}",
        f"- 今日重点推荐：{len(focus)}",
        f"- 轻量浏览灵感：{len(inspiration)}",
        f"- 股票投资信息观察：{len(finance)}",
        f"- 经典补课：{len(classic)}",
        f"- 候补可看：{len(backup)}",
        f"- 待复核项目：{len(review_pending)}",
        f"- 覆盖方向：{category_text}",
        f"- 分析方式：{llm_note}", "",
    ]
    if diagnostics.get("debug_run") or diagnostics.get("ignore_dedup") or diagnostics.get("classic_fallback"):
        lines.extend([
            "### 本次运行标记", "",
            f"- 调试运行：{'是，不更新最近推荐记录' if diagnostics.get('debug_run') else '否'}",
            f"- 忽略最近推荐去重：{'是' if diagnostics.get('ignore_dedup') else '否'}",
            f"- 经典补课兜底：{'已启用' if diagnostics.get('classic_fallback') else '未启用'}",
            "",
        ])
    lines.extend(["## 一、今日重点推荐", ""])
    _append_projects(lines, focus, 1)
    lines.extend(["## 二、轻量浏览灵感", ""])
    _append_projects(lines, inspiration, len(focus) + 1)
    lines.extend(["## 三、股票投资信息观察", ""])
    lines.extend([
        "本分区只观察信息整理、数据分析、财报/研报处理、投资复盘和可视化工具，不提供任何买卖建议。所有项目仅用于学习工具设计和信息处理流程。",
        "",
    ])
    _append_projects(lines, finance, len(focus) + len(inspiration) + 1)
    lines.extend(["## 四、经典但值得补课", ""])
    _append_projects(lines, classic, len(focus) + len(inspiration) + len(finance) + 1)
    lines.extend(["## 五、候补可看", ""])
    if backup:
        lines.extend([
            "_以下项目评分较高但因名额限制暂未进入主推荐区，下一次运行时优先考虑。_", "",
        ])
        for repo in backup:
            lines.extend([
                f"- [{repo.full_name}]({repo.html_url}) | {repo.category} | {repo.popularity_type} | 评分 {repo.final_score:.1f}",
                f"  一句话：{repo.summary_cn[:120]}",
            ])
    else:
        lines.extend(["无。", ""])
    lines.extend(["## 六、待复核项目", ""])
    if review_pending:
        lines.extend([
            "_以下项目因 LLM 调用失败、分数不足或类型偏技术库等原因，暂不进入正式推荐区，但来源有价值，下一次运行时将重新分析。_", "",
        ])
        for repo in review_pending:
            reason = repo.exclusion_reason or repo.filter_reason or "待下次分析"
            lines.extend([
                f"- [{repo.full_name}]({repo.html_url})：规则评分 {repo.rule_score:.1f}；来源 {source_labels(repo)}；",
                f"  原因：{reason}",
            ])
    else:
        lines.extend(["无。", ""])
    lines.extend(["## 七、未入选但可记录", ""])
    lines.extend(
        [
            f"- [{r.full_name}]({r.html_url})：最终评分 {r.final_score:.1f}；来源 {source_labels(r)}；未入选原因：{r.exclusion_reason or '低于最终推荐名额'}"
            for r in omitted[:10]
        ]
        or ["无。"]
    )
    if len(repos) < 3:
        counts = diagnostics.get("exclusion_counts", {})
        reason_text = "；".join(f"{reason} {count} 个" for reason, count in sorted(counts.items(), key=lambda item: item[1], reverse=True)[:6]) or "无硬排除统计"
        lines.extend([
            "", "### 为什么今天可浏览项目不足 3 个", "",
            f"- 进入 LLM 候选池数量：{diagnostics.get('candidate_count', 0)}",
            f"- 主要排除原因：{reason_text}",
            f"- seeds 文件是否全部为空：{'是' if diagnostics.get('seeds_empty') else '否'}",
            f"- 外部来源抓取失败：{'、'.join(diagnostics.get('source_diagnostics', {}).get('failed_sources', [])) or '未检测到明确失败'}",
            "- 外部来源抓取失败时，程序会继续使用 data/seeds/*.txt 中的候选。",
        ])
    source_diag = diagnostics.get("source_diagnostics", {})
    failed_sources = source_diag.get("failed_sources", [])
    source_counts = source_diag.get("source_counts", {})
    if failed_sources:
        lines.extend(["", "### 外部来源失败与 seeds 兜底", ""])
        for source in failed_sources:
            seed_links = source_counts.get(f"{source}_seeds_links", 0)
            seed_candidates = source_counts.get(f"{source}_seeds", 0)
            lines.append(
                f"- {source} 抓取失败；seeds 启用：{'是' if seed_links else '否'}；"
                f"seeds 链接数：{seed_links}；最终进入候选池：{seed_candidates}。"
            )
        lines.append("- 如果某个来源长期失败，建议手动补充对应 data/seeds/*.txt。")
    if diagnostics.get("classic_fallback"):
        lines.extend([
            "", "### 经典补课兜底说明", "",
            "- 正式浏览项目不足 3 个时，已从 data/seeds/classic_repos.txt 补入 1-2 个长期经典项目。",
            "- 这些项目会标记为“经典补课，不是今日新发现”。",
        ])
    return "\n".join(lines)


def _append_projects(lines: list[str], repos: list[Repository], start_index: int):
    if not repos:
        lines.extend(["本分区今日无达到质量门槛的项目。", ""])
    for index, repo in enumerate(repos, start_index):
        section = repo.report_section
        if section == "今日重点推荐":
            _append_focus(lines, index, repo)
        elif section == "轻量浏览灵感":
            _append_inspiration(lines, index, repo)
        elif section == "经典补课":
            _append_classic(lines, index, repo)
        elif section == "股票投资信息观察":
            _append_finance(lines, index, repo)
        elif section == "候补可看":
            _append_backup(lines, repo)
        else:
            _append_compact(lines, index, repo)


def _append_focus(lines: list[str], index: int, repo: Repository):
    """今日重点推荐：快速判断 + 详细科普，900-1400 字"""
    fallback_note = "- 推荐说明：降级推荐，按最终评分补选" if repo.is_fallback_recommendation else ""
    llm_warn = "- 注意：未完成 LLM 深度解读，内容为模板化分析" if not repo.llm_success else ""
    blocks = [
        f"### {index}. {repo.full_name}", "",
        f"- GitHub：[{repo.html_url}]({repo.html_url})",
        f"- 类型：{repo.category}",
        f"- 项目形态：{_shape_label(repo)}",
        f"- 来源：{source_labels(repo)}",
        f"- 来源分组：{_source_group_labels(repo)}",
        f"- 推荐动作：{repo.recommended_action}",
        f"- 上手难度：{repo.difficulty}",
        f"- 规则评分：{repo.rule_score:.1f} | LLM 评分：{repo.llm_score:.1f} | 最终评分：{repo.final_score:.1f}",
    ]
    if fallback_note:
        blocks.append(fallback_note)
    if llm_warn:
        blocks.append(llm_warn)
    blocks.append("")
    _append_quick_and_detail(blocks, repo)
    blocks.extend(["", "---", ""])
    lines.extend(blocks)


def _append_inspiration(lines: list[str], index: int, repo: Repository):
    """轻量浏览灵感：快速判断 + 精简科普，500-800 字"""
    llm_warn = "- 注意：未完成 LLM 深度解读" if not repo.llm_success else ""
    blocks = [
        f"### {index}. {repo.full_name}", "",
        f"- GitHub：[{repo.html_url}]({repo.html_url})",
        f"- 类型：{repo.category} | 项目形态：{_shape_label(repo)} | 热度：{repo.popularity_type}",
        f"- 来源：{source_labels(repo)} | 来源分组：{_source_group_labels(repo)}",
        f"- 推荐动作：{repo.recommended_action} | 上手难度：{repo.difficulty}",
        f"- 最终评分：{repo.final_score:.1f}",
    ]
    if llm_warn:
        blocks.append(llm_warn)
    blocks.append("")
    _append_quick_and_detail(blocks, repo)
    blocks.extend(["---", ""])
    lines.extend(blocks)


def _append_classic(lines: list[str], index: int, repo: Repository):
    """经典补课：快速判断 + 精简科普，600-900 字"""
    blocks = [
        f"### {index}. {repo.full_name}", "",
        f"- GitHub：[{repo.html_url}]({repo.html_url})",
        f"- 类型：{repo.category} | 项目形态：{_shape_label(repo)} | 热度：{repo.popularity_type}",
        f"- 来源：{source_labels(repo)} | 来源分组：{_source_group_labels(repo)} | Stars：{repo.stars:,}",
        f"- 推荐动作：{repo.recommended_action} | 上手难度：{repo.difficulty}",
        f"- 最终评分：{repo.final_score:.1f}", "",
    ]
    _append_quick_and_detail(blocks, repo)
    blocks.extend(["---", ""])
    lines.extend(blocks)


def _append_finance(lines: list[str], index: int, repo: Repository):
    blocks = [
        f"### {index}. {repo.full_name}", "",
        f"- GitHub：[{repo.html_url}]({repo.html_url})",
        f"- 类型：{repo.category} | 项目形态：{_shape_label(repo)} | 热度：{repo.popularity_type}",
        f"- 来源：{source_labels(repo)} | 来源分组：{_source_group_labels(repo)}",
        f"- 推荐动作：{repo.recommended_action} | 上手难度：{repo.difficulty}",
        f"- 最终评分：{repo.final_score:.1f}",
        "- 投资提示：本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。",
        "",
    ]
    _append_quick_and_detail(blocks, repo)
    blocks.extend(["---", ""])
    lines.extend(blocks)


def _append_quick_and_detail(blocks: list[str], repo: Repository):
    blocks.extend(["#### 快速判断", ""])
    blocks.extend([_quick_judgment(repo), ""])
    blocks.extend(["#### 详细科普", ""])
    if _is_finance_project(repo):
        blocks.extend(["##### 投资视角：这个项目能给你什么启发？", "", _investment_perspective(repo), ""])
    for index, (heading, key) in enumerate(DETAIL_SECTIONS, 1):
        blocks.extend([f"##### {index}. {heading}", "", _detail_section(repo, heading, key), ""])


def _quick_judgment(repo: Repository) -> str:
    if repo.quick_judgment.strip():
        return _sanitize_report_text(repo.quick_judgment.strip().splitlines()[0], repo)
    if repo.report_section == "今日重点推荐":
        return f"值得认真看，因为它和你的 AI 学习、vibe coding 或个人工具改造方向高度相关。"
    if repo.report_section == "轻量浏览灵感":
        return f"值得轻量浏览，因为它能提供一个可借鉴的产品想法，但暂时不一定值得深入部署。"
    return f"值得补课，因为它是成熟项目，可以帮助你理解同类工具的产品形态。"


def _extract_detail(repo: Repository, heading: str) -> str:
    if not repo.detailed_report:
        return ""
    pattern = rf"##\s*(?:\d+\.\s*)?{re.escape(heading)}\s*\n+(.+?)(?=\n##|\Z)"
    match = re.search(pattern, repo.detailed_report, re.S)
    return _sanitize_report_text(match.group(1).strip(), repo) if match else ""


def _sanitize_report_text(text: str, repo: Repository) -> str:
    if not text:
        return text
    replacements = {
        "自动决策": "辅助整理信息",
        "自动判断": "辅助形成报告草稿",
        "触发条件": "观察条件",
        "股价波动提醒": "投资信息摘要提醒",
        "策略执行": "辅助复盘",
        "根据项目输出进行投资决策": "根据项目输出进行信息整理和复盘",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    if repo.category == "股票投资与信息分析" or repo.project_shape == "finance_tool":
        action_replacements = {
            "立即体验": "看 README",
            "立即下载桌面版体验": "先看 README 和官方说明，必要时再轻量体验",
            "立即下载": "先看 README",
            "直接用它做实际投资决策": "用它学习信息整理和复盘流程",
            "不要用它做实际投资决策": "不要把它用于直接投资决策",
        }
        for old, new in action_replacements.items():
            text = text.replace(old, new)
    finance_warning = "本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"
    legacy_warning = "仅用于学习信息聚合、数据处理和报告生成思路，不用于直接投资决策。"
    if _is_finance_project(repo) and finance_warning not in text and legacy_warning not in text:
        if "风险" in text or "注意" in text or "建议" in text:
            text += " " + finance_warning
    return text


def _is_finance_project(repo: Repository) -> bool:
    return repo.category == "股票投资与信息分析" or repo.project_shape == "finance_tool"


def _investment_perspective(repo: Repository) -> str:
    extracted = _extract_detail(repo, "投资视角：这个项目能给你什么启发？")
    if extracted:
        return extracted
    text = " ".join([repo.full_name, repo.description, " ".join(repo.topics), repo.readme_text]).lower()
    data_source = "README 中需要进一步确认。"
    if any(term in text for term in ("openbb", "yfinance", "akshare", "tushare", "sec", "edgar", "filings", "csv", "dataset")):
        data_source = "它倾向于围绕公开市场数据、财报/公告、行情接口或金融数据 API 工作。"
    framework = "更适合作为信息整理、数据看板、研究流程或复盘方法参考。"
    if any(term in text for term in ("backtest", "factor", "portfolio optimization", "risk model", "valuation", "回测", "因子", "估值")):
        framework = "它可以启发你学习回测、因子分析、组合跟踪、风险模型或估值框架的表达方式。"
    results = "是否有结果展示需看 README 的截图、Notebook、Demo 或示例报告。"
    if repo.has_demo:
        results = "项目有 Demo、截图或示例结果信号，适合先看它如何把数据变成图表、报告或操作界面。"
    lines = [
        f"1. 数据来源：{data_source}",
        f"2. 分析框架：{framework}",
        f"3. 结果展示：{results}",
        "4. 投资思路启发：它更适合启发长期观察、低估值筛选、平台应用端对比、AI 卫星仓资料整理、A 股复盘这类研究流程，而不是给出买卖点。",
        "5. 和你当前偏好的关系：你可以把它当作“信息输入和研究表达”的样本，学习如何把分散数据变成可复盘的报告。",
        "6. 不能直接用于什么：不能把项目输出当成实盘买卖依据，也不能把回测结果当成未来收益承诺。",
        "本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。",
    ]
    return "\n".join(lines)


def _brainstorming(repo: Repository) -> str:
    extracted = _extract_detail(repo, "头脑风暴：这个项目还能启发出什么应用？")
    if extracted:
        return extracted
    if _is_finance_project(repo):
        idea = "持仓信息雷达"
        scene = "你有自己的长期持仓和关注股票，但每天新闻、公告、财报和研报标题太多，很难判断哪些信息真正需要复盘。"
        steps = [
            "维护一个关注股票列表，先手动录入即可。",
            "每天导入公告、新闻、研报标题或财报更新链接。",
            "让 AI 只做信息分类：与持仓相关、与行业相关、噪音信息。",
            "输出一份 Markdown 复盘摘要，保留来源链接和关键数据。",
            "每周汇总一次，观察信息变化，不输出买卖建议。",
        ]
        value = "它降低的是信息筛选成本，帮助你建立稳定的信息输入和复盘框架，而不是替你判断买卖。"
        fit = "适合马上做一个轻量 Demo，先从手动输入股票列表和新闻链接开始。"
    elif repo.project_shape in {"content_tool", "browser_extension"} or "信息聚合" in repo.category:
        idea = "个人信息剪报台"
        scene = "你每天看到很多 GitHub 项目、AI 文章、投资新闻和教程，但真正值得沉淀的内容分散在浏览器、收藏夹和聊天记录里。"
        steps = [
            "先做一个收藏入口，支持粘贴链接和一句备注。",
            "自动抓取标题、摘要和来源时间。",
            "按 AI 学习、项目灵感、投资信息、待复盘四类归档。",
            "每天生成一份 10 分钟可读的 Markdown 摘要。",
        ]
        value = "它能把碎片浏览变成可复盘的信息流，适合接入你的 GitHub 灵感雷达。"
        fit = "适合马上做一个小 Demo，可以先不做自动抓取，只做链接收集和摘要。"
    elif "编码助手" in repo.category or repo.project_shape == "developer_tool":
        idea = "项目体检工作台"
        scene = "你经常下载开源项目让 Codex 或 DeepSeek 审查，但每次都要手工整理 README、目录结构、风险点和改造目标。"
        steps = [
            "选择一个本地项目目录。",
            "读取 README、依赖文件和目录结构。",
            "生成一份项目体检卡：用途、上手方式、风险、可改造点。",
            "把体检卡交给 AI 做二次审查。",
        ]
        value = "它能把项目评审流程标准化，减少每次从零整理上下文的时间。"
        fit = "适合马上做一个小 Demo，但必须只在测试目录运行。"
    else:
        idea = "小工具灵感拆解器"
        scene = "你看到一个开源项目后，常常不知道该学它的代码、产品形态还是流程设计。"
        steps = [
            "输入一个 GitHub 链接。",
            "抓取 README 和项目元数据。",
            "用固定模板拆出核心机制、用户痛点和最小可复刻功能。",
            "输出一个一页纸的小工具改造计划。",
        ]
        value = "它能帮助你从“看项目”变成“提炼可做的小应用”，更适合 vibe coding 学习。"
        fit = "适合收藏，后续再做；如果要马上做，可以先做纯 Markdown 版本。"
    steps_text = "\n".join(f"{index}. {step}" for index, step in enumerate(steps, 1))
    return (
        f"**脑洞想法：**\n{idea}\n\n"
        f"**真实场景：**\n{scene}\n\n"
        f"**可以怎么做：**\n{steps_text}\n\n"
        f"**为什么有价值：**\n{value}\n\n"
        f"**适合你现在做吗：**\n{fit}"
    )


def _detail_section(repo: Repository, heading: str, key: str) -> str:
    extracted = _extract_detail(repo, heading)
    if key == "risks":
        base = extracted or repo.risk_note or "注意 README 中的权限、数据、安装和依赖风险。"
        local_terms = ("run command", "execute command", "shell", "terminal", "read files", "write files",
                       "file system", "filesystem", "browser control", "control browser", "edit code",
                       "modify code", "code review", "local files", "desktop app")
        local_text = " ".join([repo.full_name, repo.description, repo.readme_text]).lower()
        warning = "不要直接在重要项目目录运行，建议先新建测试文件夹，避免误改代码或泄露 API Key。"
        if ("coding" in repo.category.lower() or "编码助手" in repo.category or any(term in local_text for term in local_terms)) and warning not in base:
            base += " " + warning
        if any(word in (repo.full_name + repo.description).lower() for word in ("scraper", "crawler", "rss", "news", "paper")):
            scrape_warning = "如果涉及网页抓取，要注意网站服务条款、账号安全和数据来源合法性。"
            if scrape_warning not in base:
                base += " " + scrape_warning
        if "股票" in repo.category or "投资" in repo.category:
            invest_warning = "本项目只用于学习信息收集、数据处理、研究框架、回测表达或复盘方法，不构成投资建议，不作为实盘买卖依据。"
            if invest_warning not in base:
                base += " " + invest_warning
        return base
    if extracted:
        return extracted
    if key == "what_is_it":
        return repo.summary_cn or f"{repo.full_name} 是一个开源工具，建议先从 README 和示例理解它的实际用途。"
    if key == "pain_point":
        return repo.inspiration or "它尝试解决信息分散、手工处理重复、工具体验不够顺手这类问题。"
    if key == "use_case":
        if repo.category == "技术库 / 其他":
            return "这个项目不适合你当前阶段改造，最多适合了解背后的技术概念。"
        return "你可以把它当作一个 GitHub 项目评审样本：先看它解决什么问题，再让 Codex 或 DeepSeek 帮你分析是否能改造成自己的小工具。"
    if key == "how_it_works":
        return "第一步，读取或接收用户配置；第二步，处理数据或调用模型；第三步，把结果整理成用户能消费的界面、文件或报告。具体实现建议阅读 README，不需要一开始深入源码。"
    if key == "can_normal_people_use":
        parts = [
            f"上手难度：{repo.difficulty or '需阅读 README 后判断'}。",
            f"网页 Demo：{'有' if repo.homepage else '未确认'}；桌面应用：需看 README；浏览器插件：需看 README。",
            "是否需要命令行、Docker、API Key 或显卡：需按 README 安装说明确认。",
            "是否适合非程序员：如果有 Demo 或简单安装方式，可以轻量体验；如果需要复杂部署，建议只学习想法。",
        ]
        return "\n".join(parts)
    if key == "personal_meaning":
        return repo.personal_value or repo.suitable_reason or "它可以作为你学习 AI 工具产品设计、GitHub 项目评审和个人小工具改造的参考。"
    if key == "transformation_ideas":
        if repo.category == "技术库 / 其他":
            return "不建议改造，只建议学习概念：这个项目更偏底层技术或验证思路，不适合直接变成你的个人工具。"
        return repo.adaptation_idea or "轻量复刻核心流程：只选一个最小功能，改造成自己的日报、摘要、阅读、项目评审或办公自动化小工具。"
    if key == "brainstorming":
        return _brainstorming(repo)
    if key == "overinvest_warning":
        return repo.overinvest_reason or "不要一开始就深入部署或读源码。先确认它是否真的有 Demo、明确使用场景和适合你的改造价值。"
    if key == "my_recommendation":
        return _sanitize_report_text(f"我的建议：{repo.recommended_action or '看 README'}。原因是它当前更适合作为灵感参考，是否深入要看 README、Demo 和部署门槛。", repo)
    if key == "three_sentence_summary":
        return _sanitize_report_text(f"{repo.full_name} 是一个和 {repo.category or '开源工具'} 相关的项目。\n它有趣的地方在于：{repo.innovation_point or '提供了一个值得观察的实现思路'}。\n你现在应该先按“{repo.recommended_action or '看 README'}”处理它，不要盲目投入。", repo)
    return _sanitize_report_text(repo.summary_cn or "暂无补充说明。", repo)


def _append_backup(lines: list[str], repo: Repository):
    """候补可看：快速判断 + 一句话，200-400 字"""
    blocks = [
        f"- [{repo.full_name}]({repo.html_url}) | {repo.category} | {repo.popularity_type} | 评分 {repo.final_score:.1f}",
        f"  {repo.quick_judgment or repo.summary_cn}",
        f"  候补原因：高分但因名额限制暂未进入主推荐区，下次优先考虑。",
    ]
    lines.extend(blocks)


def _append_compact(lines: list[str], index: int, repo: Repository):
    """紧凑格式，用于未定义分区"""
    lines.extend([
        f"### {index}. {repo.full_name}", "",
        f"- GitHub：[{repo.html_url}]({repo.html_url})",
        f"- 类型：{repo.category} | 最终评分：{repo.final_score:.1f}", "",
        f"**一句话说明**：{repo.summary_cn}", "", "---", "",
    ])


def _html_paragraphs(text: str) -> str:
    safe = _e(text).replace("\r\n", "\n").replace("\r", "\n")
    blocks = [block.strip() for block in re.split(r"\n{2,}", safe) if block.strip()]
    if not blocks:
        return "<p>暂无补充说明。</p>"
    return "".join(f"<p>{block.replace(chr(10), '<br>')}</p>" for block in blocks)


def _detail_html(repo: Repository) -> str:
    sections = []
    if _is_finance_project(repo):
        sections.append(
            f"""<section class="detail-section">
              <h4>投资视角：这个项目能给你什么启发？</h4>
              {_html_paragraphs(_investment_perspective(repo))}
            </section>"""
        )
    for index, (heading, key) in enumerate(DETAIL_SECTIONS, 1):
        sections.append(
            f"""<section class="detail-section">
              <h4>{index}. {_e(heading)}</h4>
              {_html_paragraphs(_detail_section(repo, heading, key))}
            </section>"""
        )
    return "".join(sections)


def _project_card(repo: Repository, index: int) -> str:
    kind = "热门" if repo.popularity_type == "hot" else "潜力"
    topics = "".join(f"<span>{_e(topic)}</span>" for topic in repo.topics[:5])
    detail_id = f"detail-{index}"
    return f"""
    <article class="project" id="project-{index}">
      <div class="project-top">
        <div class="rank">{index:02d}</div>
        <div class="project-title">
          <div class="eyebrow">{_e(repo.category)} · {kind}</div>
          <h2>{_e(repo.full_name)}</h2>
          <p class="lede">{_e(repo.summary_cn)}</p>
        </div>
        <div class="score" style="--score:{min(100, repo.final_score):.0f}">
          <strong>{repo.final_score:.1f}</strong><span>综合评分</span>
        </div>
      </div>
      <div class="meta-strip">
        <span><b>{repo.stars:,}</b> Stars</span>
        <span><b>{_e(repo.difficulty or "需看 README")}</b> 上手难度</span>
        <span><b>{_e(_shape_label(repo))}</b> 项目形态</span>
        <span><b>{_e(repo.recommended_action or "看 README")}</b> 建议动作</span>
      </div>
      <div class="source-note"><b>信息来源：{_e(source_labels(repo))} · {_e(_source_group_labels(repo))}</b><span>{_e(repo.source_reason)} {_e(repo.source_bias)}</span><em>来源分 +{repo.source_score:.1f}</em></div>
      <div class="quick-judgment"><label>快速判断</label><p>{_e(_quick_judgment(repo))}</p></div>
      <div class="topics">{topics}</div>
      <div class="insight-grid">
        <section><label>创新点</label><p>{_e(repo.innovation_point)}</p></section>
        <section><label>对你的启发</label><p>{_e(repo.inspiration)}</p></section>
        <section class="accent"><label>可以改造成什么</label><p>{_e(repo.adaptation_idea)}</p></section>
        <section><label>为什么适合你</label><p>{_e(repo.suitable_reason)}</p></section>
        <section><label>不适合投入太多的原因</label><p>{_e(repo.overinvest_reason)}</p></section>
        <section><label>风险与不足</label><p>{_e(repo.risk_note)}</p></section>
      </div>
      <button class="detail-toggle" type="button" data-target="{detail_id}" onclick="toggleDetail('{detail_id}', this)">展开详细科普</button>
      <div class="detail-panel" id="{detail_id}">
        <div class="detail-title">详细科普 · 12 个小节</div>
        {_detail_html(repo)}
      </div>
      <div class="project-foot">
        <div class="bar-group">
          <div><span>规则评分</span><i style="--w:{repo.rule_score:.0f}%"></i><b>{repo.rule_score:.1f}</b></div>
          <div><span>LLM 评分</span><i style="--w:{repo.llm_score:.0f}%"></i><b>{repo.llm_score:.1f}</b></div>
        </div>
        <a href="{_e(repo.html_url)}" target="_blank" rel="noopener">打开 GitHub ↗</a>
      </div>
    </article>"""


def _render_html(title, now, repos, omitted, review_pending, backup, hot, categories, llm_used) -> str:
    cards = "".join(_project_card(repo, i) for i, repo in enumerate(repos, 1))
    nav = "".join(
        f'<a href="#project-{i}"><b>{i:02d}</b><span>{_e(repo.full_name)}</span><em>{repo.final_score:.1f}</em></a>'
        for i, repo in enumerate(repos, 1)
    )
    backup_html = "".join(
        f'<li><a href="{_e(r.html_url)}" target="_blank">{_e(r.full_name)}</a><span>{r.final_score:.1f} · {_e(r.category)} · {_e(r.summary_cn[:80])}</span></li>'
        for r in backup
    ) or "<li><span>今天没有候补项目。</span></li>"
    omitted_html = "".join(
        f'<li><a href="{_e(r.html_url)}" target="_blank">{_e(r.full_name)}</a><span>{r.final_score:.1f} · {_e(r.exclusion_reason or "低于最终推荐名额")}</span></li>'
        for r in omitted[:10]
    ) or "<li><span>今天没有值得额外记录的项目。</span></li>"
    category_text = " · ".join(_e(c) for c in categories) or "暂无方向"
    empty = '<div class="empty">今日无高质量推荐。宁缺毋滥，明天继续观察。</div>' if not repos else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)}</title>
<style>
:root{{--paper:#f3f0e8;--ink:#171914;--muted:#686b62;--line:#c9c7bd;--acid:#c7ff35;--dark:#20241d;--red:#e55d42}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Sans SC","Microsoft YaHei",sans-serif;line-height:1.7}}
body:before{{content:"";position:fixed;inset:0;pointer-events:none;opacity:.16;background-image:radial-gradient(#171914 0.6px,transparent .6px);background-size:5px 5px}}
a{{color:inherit}}.shell{{max-width:1440px;margin:auto;padding:28px}}.masthead{{border-top:8px solid var(--ink);border-bottom:1px solid var(--ink);padding:18px 0 12px;display:flex;justify-content:space-between;align-items:end}}
.brand{{font:800 13px/1 monospace;letter-spacing:.18em;text-transform:uppercase}}.issue{{font:12px/1.4 monospace;color:var(--muted);text-align:right}}
.hero{{display:grid;grid-template-columns:1.6fr .8fr;gap:40px;padding:62px 0 52px;border-bottom:1px solid var(--ink)}}
.hero h1{{font-family:Georgia,"Noto Serif SC",serif;font-size:clamp(54px,9vw,128px);line-height:.88;letter-spacing:-.07em;margin:0 0 28px;max-width:900px}}
.hero h1 mark{{background:var(--acid);padding:0 .08em}}.dek{{font-size:18px;max-width:680px;color:#44483e;margin:0}}
.stat-grid{{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--ink);align-self:end}}.stat{{min-height:120px;padding:18px;border-right:1px solid var(--ink);border-bottom:1px solid var(--ink)}}
.stat:nth-child(2n){{border-right:0}}.stat:nth-last-child(-n+2){{border-bottom:0}}.stat strong{{display:block;font:700 52px/1 Georgia,serif}}.stat span{{font:11px monospace;letter-spacing:.12em;color:var(--muted)}}
.rail-layout{{display:grid;grid-template-columns:260px 1fr;gap:44px;padding-top:36px}}.rail{{position:sticky;top:20px;align-self:start}}.rail h3,.section-kicker{{font:700 11px monospace;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}}
.rail a{{display:grid;grid-template-columns:32px 1fr auto;gap:8px;padding:12px 0;border-bottom:1px solid var(--line);text-decoration:none;font-size:12px}}.rail a b,.rail a em{{font:12px monospace;font-style:normal}}.rail a:hover span{{text-decoration:underline}}
.brief{{margin:0 0 42px;padding:22px 0;border-top:1px solid var(--ink);border-bottom:1px solid var(--ink);display:flex;justify-content:space-between;gap:30px}}.brief strong{{font-family:Georgia,serif;font-size:22px}}.brief span{{color:var(--muted);font-size:13px;text-align:right}}
.project{{padding:0 0 64px;margin-bottom:68px;border-bottom:3px solid var(--ink);scroll-margin-top:24px}}.project-top{{display:grid;grid-template-columns:70px 1fr 116px;gap:20px;align-items:start}}
.rank{{font:700 44px/1 Georgia,serif;color:var(--muted)}}.eyebrow{{font:700 11px monospace;letter-spacing:.13em;text-transform:uppercase;margin-bottom:8px}}
.project h2{{font-family:Georgia,"Noto Serif SC",serif;font-size:clamp(34px,5vw,72px);line-height:1;margin:0 0 18px;letter-spacing:-.045em;overflow-wrap:anywhere}}.lede{{font-size:17px;max-width:820px;margin:0;color:#40443b}}
.score{{width:108px;height:108px;border-radius:50%;display:grid;place-content:center;text-align:center;background:conic-gradient(var(--acid) calc(var(--score)*1%),#d7d5cb 0);position:relative}}.score:after{{content:"";position:absolute;inset:9px;border-radius:50%;background:var(--paper)}}.score strong,.score span{{position:relative;z-index:1}}.score strong{{font:700 28px/1 Georgia,serif}}.score span{{font:9px monospace;margin-top:4px}}
.meta-strip{{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--ink);margin:28px 0 12px}}.meta-strip span{{padding:13px 15px;border-right:1px solid var(--ink);font:11px monospace;color:var(--muted)}}.meta-strip span:last-child{{border:0}}.meta-strip b{{display:block;color:var(--ink);font-size:13px;margin-bottom:2px}}
.topics{{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:28px}}.topics span{{border:1px solid var(--line);padding:3px 8px;font:10px monospace;color:var(--muted)}}
.source-note{{display:grid;grid-template-columns:auto 1fr auto;gap:15px;align-items:start;margin:12px 0 24px;padding:14px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);font-size:12px}}.source-note b,.source-note em{{font:11px monospace;font-style:normal}}.source-note span{{color:var(--muted)}}
.insight-grid{{display:grid;grid-template-columns:1fr 1fr;border-top:1px solid var(--ink);border-left:1px solid var(--ink)}}.insight-grid section{{padding:24px;border-right:1px solid var(--ink);border-bottom:1px solid var(--ink);min-height:180px}}.insight-grid section.accent{{background:var(--acid)}}.insight-grid label{{font:700 11px monospace;letter-spacing:.12em;text-transform:uppercase}}.insight-grid p{{margin:15px 0 0;font-size:14px}}
.quick-judgment{{margin:18px 0 18px;padding:18px 20px;border:2px solid var(--ink);background:#fffdf6;box-shadow:5px 5px 0 rgba(24,25,20,.08)}}.quick-judgment label{{display:block;font:800 11px monospace;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin-bottom:8px}}.quick-judgment p{{margin:0;font-size:18px;line-height:1.75}}
.expand-controls{{display:flex;gap:10px;justify-content:flex-end;margin:-18px 0 28px}}.expand-controls button,.detail-toggle{{border:1px solid var(--ink);background:var(--dark);color:white;padding:11px 14px;font:700 12px monospace;cursor:pointer}}.expand-controls button:hover,.detail-toggle:hover{{background:var(--acid);color:var(--ink)}}.detail-toggle{{margin:22px 0 0}}
.detail-panel{{display:none;margin:16px 0 26px;border:1px solid var(--ink);background:#fffdf6;padding:24px}}.detail-panel.open{{display:block}}.detail-title{{font:800 12px monospace;letter-spacing:.16em;text-transform:uppercase;color:var(--muted);border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:18px}}.detail-section{{padding:18px 0;border-bottom:1px solid var(--line)}}.detail-section:last-child{{border-bottom:0}}.detail-section h4{{font:700 22px/1.35 "Noto Serif SC",Georgia,serif;margin:0 0 12px}}.detail-section p{{margin:0 0 12px;font-size:15px;line-height:1.85}}.detail-section p:last-child{{margin-bottom:0}}
.project-foot{{display:grid;grid-template-columns:1fr auto;gap:30px;align-items:end;margin-top:20px}}.project-foot>a{{background:var(--dark);color:white;padding:13px 18px;text-decoration:none;font:12px monospace}}.project-foot>a:hover{{background:var(--acid);color:var(--ink)}}
.bar-group div{{display:grid;grid-template-columns:70px 1fr 38px;gap:10px;align-items:center;font:10px monospace;margin-top:7px}}.bar-group i{{height:5px;background:linear-gradient(90deg,var(--ink) var(--w),var(--line) 0)}}.bar-group b{{text-align:right}}
.watchlist{{margin:80px 0 50px;border-top:6px solid var(--ink);padding-top:20px}}.watchlist h2{{font:700 48px/1 Georgia,serif;margin:0 0 24px}}.watchlist ul{{list-style:none;padding:0;margin:0;border-top:1px solid var(--line)}}.watchlist li{{display:flex;justify-content:space-between;border-bottom:1px solid var(--line);padding:12px 0;font:12px monospace}}.watchlist a{{text-decoration:none}}.watchlist a:hover{{text-decoration:underline}}.empty{{padding:80px 30px;border:1px solid var(--ink);font:32px Georgia,serif;text-align:center}}
footer{{border-top:1px solid var(--ink);padding:20px 0 50px;display:flex;justify-content:space-between;font:10px monospace;color:var(--muted)}}.print-btn{{position:fixed;right:20px;bottom:20px;border:1px solid var(--ink);background:var(--acid);padding:12px 16px;font:700 11px monospace;cursor:pointer}}
@media(max-width:900px){{.shell{{padding:18px}}.hero,.rail-layout{{grid-template-columns:1fr}}.hero{{gap:24px;padding:38px 0}}.rail{{display:none}}.project-top{{grid-template-columns:45px 1fr}}.score{{grid-column:2;width:84px;height:84px;margin-top:10px}}.meta-strip{{grid-template-columns:1fr 1fr}}.meta-strip span:nth-child(2){{border-right:0}}.meta-strip span:nth-child(-n+2){{border-bottom:1px solid var(--ink)}}.insight-grid{{grid-template-columns:1fr}}.project-foot{{grid-template-columns:1fr}}}}
@media print{{.print-btn,.rail{{display:none}}body{{background:white}}body:before{{display:none}}.shell{{max-width:none}}.rail-layout{{display:block}}.project{{break-inside:avoid}}}}
</style>
</head>
<body>
<button class="print-btn" onclick="window.print()">打印 / PDF</button>
<main class="shell">
  <header class="masthead"><div class="brand">GitHub Inspiration Radar / Daily</div><div class="issue">ISSUE {now:%Y.%m.%d}<br>{now:%H:%M} · AI CURATED</div></header>
  <section class="hero">
    <div><div class="section-kicker">OPEN SOURCE INTELLIGENCE FOR BUILDERS</div><h1>今日值得<br><mark>动手</mark>的项目</h1><p class="dek">不是 GitHub 热榜搬运，而是一份面向 vibe coding 学习者的开源灵感编辑日报。重点关注：能学什么、能改造成什么，以及投入前要注意什么。</p></div>
    <div class="stat-grid"><div class="stat"><strong>{len(repos)}</strong><span>精选项目</span></div><div class="stat"><strong>{hot}</strong><span>热门项目</span></div><div class="stat"><strong>{len(repos)-hot}</strong><span>潜力项目</span></div><div class="stat"><strong>{len(categories)}</strong><span>覆盖方向</span></div></div>
  </section>
  <div class="rail-layout">
    <aside class="rail"><h3>今日目录</h3>{nav}</aside>
    <div>
      <div class="brief"><strong>{'发现了值得进一步体验的项目。' if repos else '今日暂无高质量推荐。'}</strong><span>{category_text}<br>{'DeepSeek 已参与深度解读' if llm_used else '仅使用规则筛选'}</span></div>
      <div class="expand-controls"><button type="button" onclick="setAllDetails(true)">全部展开</button><button type="button" onclick="setAllDetails(false)">全部收起</button></div>
      {cards}{empty}
      <section class="watchlist"><div class="section-kicker">BACKUP QUEUE</div><h2>候补可看</h2><ul>{backup_html}</ul></section>
      <section class="watchlist"><div class="section-kicker">REVIEW PENDING</div><h2>待复核项目</h2><ul>{"".join(
        f'<li><a href="{_e(r.html_url)}" target="_blank">{_e(r.full_name)}</a><span>规则 {r.rule_score:.1f} · {_e(r.exclusion_reason or r.filter_reason or "待下次分析")}</span></li>'
        for r in review_pending
      ) or "<li><span>今天没有待复核项目。</span></li>"}</ul></section>
      <section class="watchlist"><div class="section-kicker">WATCHLIST</div><h2>未入选，但值得记录</h2><ul>{omitted_html}</ul></section>
    </div>
  </div>
  <footer><span>GitHub 灵感雷达 Lite V0.2.5</span><span>信息整理与学习参考，不构成投资建议</span></footer>
</main>
<script>
function toggleDetail(id, button) {{
  const panel = document.getElementById(id);
  if (!panel) return;
  const open = panel.classList.toggle('open');
  button.textContent = open ? '收起详细科普' : '展开详细科普';
}}
function setAllDetails(open) {{
  document.querySelectorAll('.detail-panel').forEach(panel => panel.classList.toggle('open', open));
  document.querySelectorAll('.detail-toggle').forEach(button => {{
    button.textContent = open ? '收起详细科普' : '展开详细科普';
  }});
}}
</script>
</body></html>"""


def save_report(root: Path, markdown: str, html: str | None = None, debug: bool = False) -> tuple[Path, Path | None]:
    directory = root / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now():%Y-%m-%d-%H%M%S}{'-debug' if debug else ''}"
    md_path = directory / f"{stem}.md"
    md_path.write_text(markdown, encoding="utf-8")
    html_path = None
    if html is not None:
        html_path = directory / f"{stem}.html"
        html_path.write_text(html, encoding="utf-8")
    try:
        update_report_archive(root)
    except OSError as exc:
        print(f"日报存档页更新失败：{exc}")
    return md_path, html_path


def update_report_archive(root: Path) -> Path:
    reports_dir = root / "reports"
    desktop = Path(os.path.expanduser("~/Desktop"))
    archive_path = desktop / "GitHub灵感雷达日报存档.html"
    desktop.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    records = _collect_report_records(reports_dir)
    archive_path.write_text(_render_archive_html(records, reports_dir), encoding="utf-8")
    return archive_path


def _collect_report_records(reports_dir: Path) -> list[dict]:
    grouped: dict[str, dict] = {}
    for path in reports_dir.glob("*.*"):
        if path.suffix.lower() not in {".md", ".html"}:
            continue
        item = grouped.setdefault(path.stem, {"stem": path.stem, "md": None, "html": None})
        item[path.suffix.lower().lstrip(".")] = path

    records = []
    for stem, item in grouped.items():
        md_path = item.get("md")
        html_path = item.get("html")
        text = ""
        if md_path and md_path.exists():
            text = md_path.read_text(encoding="utf-8", errors="replace")
        title = _first_match(text, r"^#\s+(.+)$", f"GitHub 灵感雷达日报 - {stem}")
        overview = {
            "recommended": _first_match(text, r"推荐项目数量：(\d+)", "0"),
            "focus": _first_match(text, r"今日重点推荐：(\d+)", "0"),
            "inspiration": _first_match(text, r"轻量浏览灵感：(\d+)", "0"),
            "classic": _first_match(text, r"经典补课：(\d+)", "0"),
            "pending": _first_match(text, r"待复核项目：(\d+)", "0"),
            "categories": _first_match(text, r"覆盖方向：(.+)", "未记录"),
        }
        projects = re.findall(r"^###\s+\d+\.\s+(.+)$", text, re.M)
        timestamp = _timestamp_from_stem(stem)
        records.append({
            "stem": stem,
            "title": title,
            "date": timestamp.strftime("%Y-%m-%d") if timestamp else stem[:10],
            "time": timestamp.strftime("%H:%M") if timestamp else "",
            "sort": timestamp.isoformat() if timestamp else stem,
            "md_uri": md_path.resolve().as_uri() if md_path else "",
            "html_uri": html_path.resolve().as_uri() if html_path else "",
            "md_name": md_path.name if md_path else "",
            "html_name": html_path.name if html_path else "",
            "overview": overview,
            "projects": projects[:12],
            "project_text": " ".join(projects),
        })
    return sorted(records, key=lambda record: record["sort"], reverse=True)


def _first_match(text: str, pattern: str, fallback: str) -> str:
    match = re.search(pattern, text, re.M)
    return match.group(1).strip() if match else fallback


def _timestamp_from_stem(stem: str) -> datetime | None:
    for fmt in ("%Y-%m-%d-%H%M%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(stem, fmt)
        except ValueError:
            continue
    return None


def _render_archive_html(records: list[dict], reports_dir: Path) -> str:
    payload = json.dumps(records, ensure_ascii=False)
    latest = records[0] if records else {}
    total_reports = len(records)
    total_html = sum(1 for record in records if record["html_uri"])
    total_projects = sum(int(record["overview"]["recommended"]) for record in records)
    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GitHub 灵感雷达日报存档</title>
<style>
:root{{--paper:#f4f1e8;--ink:#181914;--muted:#6b6f64;--line:#cbc7bb;--acid:#c7ff35;--card:#fffdf6;--dark:#20241d}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Microsoft YaHei","Noto Sans SC",Arial,sans-serif;line-height:1.65}}
body:before{{content:"";position:fixed;inset:0;pointer-events:none;opacity:.12;background-image:radial-gradient(#111 0.6px,transparent .6px);background-size:5px 5px}}
a{{color:inherit}}.shell{{max-width:1320px;margin:0 auto;padding:28px 24px 70px;position:relative}}
.mast{{border-top:8px solid var(--ink);border-bottom:1px solid var(--ink);padding:18px 0;display:flex;justify-content:space-between;gap:20px;align-items:flex-end}}
.brand{{font:800 12px/1.2 ui-monospace,Consolas,monospace;letter-spacing:.18em;text-transform:uppercase;color:var(--muted)}}.stamp{{font:12px ui-monospace,Consolas,monospace;text-align:right;color:var(--muted)}}
.hero{{display:grid;grid-template-columns:1.45fr .85fr;gap:42px;padding:58px 0 44px;border-bottom:1px solid var(--ink)}}
h1{{font-family:Georgia,"Noto Serif SC",serif;font-size:clamp(48px,8vw,112px);line-height:.9;letter-spacing:-.065em;margin:0 0 24px}}mark{{background:var(--acid);padding:0 .08em}}
.dek{{font-size:18px;color:#44483e;max-width:720px;margin:0}}.stats{{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--ink);align-self:end;background:rgba(255,255,255,.25)}}
.stat{{padding:18px;min-height:112px;border-right:1px solid var(--ink);border-bottom:1px solid var(--ink)}}.stat:nth-child(2n){{border-right:0}}.stat:nth-last-child(-n+2){{border-bottom:0}}
.stat strong{{display:block;font:700 48px/1 Georgia,serif}}.stat span{{font:11px ui-monospace,Consolas,monospace;color:var(--muted);letter-spacing:.12em;text-transform:uppercase}}
.toolbar{{display:grid;grid-template-columns:1fr auto auto;gap:12px;padding:24px 0;position:sticky;top:0;background:rgba(244,241,232,.92);backdrop-filter:blur(8px);z-index:3;border-bottom:1px solid var(--line)}}
input,select,button{{font:14px inherit;border:1px solid var(--ink);background:var(--card);padding:12px 14px}}button{{background:var(--dark);color:white;cursor:pointer}}button:hover{{background:var(--acid);color:var(--ink)}}
.latest{{margin:24px 0 30px;padding:20px 22px;border:1px solid var(--ink);background:var(--acid);display:grid;grid-template-columns:1fr auto;gap:20px;align-items:center}}
.latest h2{{font:700 28px/1.1 Georgia,serif;margin:0 0 8px}}.latest p{{margin:0;color:#30342d}}.latest a{{display:inline-block;background:var(--dark);color:white;text-decoration:none;padding:12px 16px;font:12px ui-monospace,Consolas,monospace}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:18px}}.card{{background:var(--card);border:1px solid var(--ink);padding:18px;display:flex;flex-direction:column;min-height:310px;box-shadow:5px 5px 0 rgba(24,25,20,.08)}}
.card-top{{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:14px}}.date{{font:700 32px/1 Georgia,serif}}.time{{font:12px ui-monospace,Consolas,monospace;color:var(--muted);text-align:right}}
.card h3{{font-size:18px;line-height:1.25;margin:0 0 14px;overflow-wrap:anywhere}}.meta{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:12px}}
.pill{{border:1px solid var(--line);padding:8px;background:#f8f6ee}}.pill b{{display:block;font-size:18px;line-height:1}}.pill span{{font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}}
.cats{{font-size:12px;color:var(--muted);min-height:38px;margin-bottom:12px}}.projects{{font-size:13px;margin:0 0 16px;padding-left:18px;flex:1}}.projects li{{margin:3px 0}}
.actions{{display:flex;gap:8px;flex-wrap:wrap;margin-top:auto}}.actions a{{text-decoration:none;border:1px solid var(--ink);padding:9px 11px;font:12px ui-monospace,Consolas,monospace;background:white}}.actions a.primary{{background:var(--dark);color:white}}.actions a:hover{{background:var(--acid);color:var(--ink)}}
.empty{{padding:60px;border:1px solid var(--ink);text-align:center;font:26px Georgia,serif}}footer{{margin-top:36px;border-top:1px solid var(--ink);padding-top:18px;color:var(--muted);font:11px ui-monospace,Consolas,monospace;display:flex;justify-content:space-between;gap:20px}}
@media(max-width:760px){{.hero,.toolbar,.latest{{grid-template-columns:1fr}}h1{{font-size:56px}}.stats{{grid-template-columns:1fr 1fr}}}}
</style>
</head>
<body>
<main class="shell">
  <header class="mast"><div><div class="brand">GitHub Inspiration Radar</div><strong>Local Report Archive</strong></div><div class="stamp">UPDATED {escape(updated_at)}<br>{escape(str(reports_dir.resolve()))}</div></header>
  <section class="hero">
    <div><h1>日报<br><mark>存档</mark></h1><p class="dek">所有生成过的 GitHub 灵感雷达日报都在这里。优先打开 HTML 精美版；没有 HTML 的早期日报，可以打开 Markdown 原文回看。</p></div>
    <div class="stats"><div class="stat"><strong>{total_reports}</strong><span>Reports</span></div><div class="stat"><strong>{total_html}</strong><span>HTML Pages</span></div><div class="stat"><strong>{total_projects}</strong><span>Recommended</span></div><div class="stat"><strong>{escape(latest.get("date", "-"))}</strong><span>Latest</span></div></div>
  </section>
  <section class="toolbar">
    <input id="q" placeholder="搜索项目、日期、方向，例如 DeepSeek / 2026-06-05 / 信息聚合">
    <select id="kind"><option value="all">全部日报</option><option value="html">有 HTML</option><option value="md-only">仅 Markdown</option></select>
    <button id="clear">清空</button>
  </section>
  <section id="latest" class="latest"></section>
  <section id="grid" class="grid"></section>
  <footer><span>GitHub 灵感雷达 Lite · Archive</span><span>本页为本地静态索引；新增日报后程序会自动重建。</span></footer>
</main>
<script>
const reports = {payload};
const grid = document.getElementById('grid');
const q = document.getElementById('q');
const kind = document.getElementById('kind');
const latest = document.getElementById('latest');
document.getElementById('clear').onclick = () => {{ q.value=''; kind.value='all'; render(); }};
q.oninput = render; kind.onchange = render;
function esc(s) {{ return String(s || '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c])); }}
function actionLinks(r) {{
  const links = [];
  if (r.html_uri) links.push(`<a class="primary" href="${{r.html_uri}}">打开 HTML</a>`);
  if (r.md_uri) links.push(`<a href="${{r.md_uri}}">打开 Markdown</a>`);
  return links.join('');
}}
function card(r) {{
  const projects = (r.projects || []).slice(0, 5).map(p => `<li>${{esc(p)}}</li>`).join('') || '<li>无推荐项目</li>';
  return `<article class="card">
    <div class="card-top"><div><div class="date">${{esc(r.date.slice(5))}}</div><h3>${{esc(r.title)}}</h3></div><div class="time">${{esc(r.time)}}<br>${{r.html_uri ? 'HTML' : 'MD'}}</div></div>
    <div class="meta"><div class="pill"><b>${{esc(r.overview.recommended)}}</b><span>推荐</span></div><div class="pill"><b>${{esc(r.overview.focus)}}</b><span>重点</span></div><div class="pill"><b>${{esc(r.overview.inspiration)}}</b><span>灵感</span></div></div>
    <div class="cats">${{esc(r.overview.categories)}}</div>
    <ol class="projects">${{projects}}</ol>
    <div class="actions">${{actionLinks(r)}}</div>
  </article>`;
}}
function render() {{
  const term = q.value.trim().toLowerCase();
  const mode = kind.value;
  let list = reports.filter(r => {{
    if (mode === 'html' && !r.html_uri) return false;
    if (mode === 'md-only' && r.html_uri) return false;
    if (!term) return true;
    return [r.title, r.date, r.time, r.overview.categories, r.project_text].join(' ').toLowerCase().includes(term);
  }});
  const top = reports[0];
  latest.innerHTML = top ? `<div><h2>最新日报：${{esc(top.date)}} ${{esc(top.time)}}</h2><p>${{esc(top.overview.categories)}} · 推荐 ${{esc(top.overview.recommended)}} 个 · 候补/待复核也在原文中保留。</p></div><div>${{actionLinks(top)}}</div>` : '<div><h2>暂无日报</h2><p>运行 python main.py discover 后会自动出现在这里。</p></div>';
  grid.innerHTML = list.length ? list.map(card).join('') : '<div class="empty">没有匹配的日报</div>';
}}
render();
</script>
</body>
</html>"""


def print_summary(repos: list[Repository], paths: tuple[Path, Path | None]):
    print(f"Markdown 报告：{paths[0]}")
    if paths[1]:
        print(f"HTML 日报：{paths[1]}")
    if not repos:
        print("今日无高质量推荐。")
    for repo in repos:
        print(f"- {repo.full_name} | {repo.category} | {repo.popularity_type} | {source_labels(repo)} | {repo.final_score:.1f}")


def print_analysis(repo: Repository, llm_used: bool):
    print(f"项目：{repo.full_name}")
    print(f"GitHub：{repo.html_url}")
    print(f"类型：{repo.category} | 热度/潜力：{repo.popularity_type}")
    print(f"信息来源：{source_labels(repo)} | 来源评分：{repo.source_score:.1f}")
    print(f"规则评分：{repo.rule_score:.1f} | LLM 评分：{repo.llm_score:.1f} | 最终评分：{repo.final_score:.1f}")
    if not llm_used:
        print("提示：未配置 LLM，已跳过中文深度解读。")
    print(f"一句话说明：{repo.summary_cn}")
    print(f"创新点：{repo.innovation_point}")
    print(f"启发：{repo.inspiration}")
    print(f"可改造方向：{repo.adaptation_idea}")
    print(f"风险与不足：{repo.risk_note}")
    print(f"推荐动作：{repo.recommended_action}")
