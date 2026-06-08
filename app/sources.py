from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import re

import requests

from .github_client import GitHubClient
from .models import Repository


SOURCE_LABELS = {
    "github_search": "GitHub Search", "github_trending": "GitHub Trending",
    "trendshift": "Trendshift", "openalternative": "OpenAlternative",
    "hackernews_showhn": "Hacker News Show HN", "awesome_lists": "Awesome Lists",
    "bestofjs": "Best of JS", "libhunt": "LibHunt", "producthunt": "Product Hunt",
    "selfhst_apps": "Selfh.st Apps", "gitlab": "GitLab Seeds", "codeberg": "Codeberg Seeds",
    "sourceforge": "SourceForge Seeds", "gitee": "Gitee Seeds", "reddit": "Reddit Links",
    "finance_repos": "Finance Seeds", "manual": "Manual Seeds",
    "classic": "经典补课池",
}
SOURCE_POINTS = {
    "github_search": 0, "github_trending": 3, "trendshift": 8, "openalternative": 8,
    "hackernews_showhn": 10, "awesome_lists": 5, "bestofjs": 5, "libhunt": 5,
    "producthunt": 8, "selfhst_apps": 8, "gitlab": 3, "codeberg": 3, "sourceforge": 2,
    "gitee": 2, "reddit": 4, "finance_repos": 8, "manual": 3, "classic": 5,
}
SOURCE_GROUPS = {
    "github_search": "code_hosting",
    "github_trending": "trend",
    "trendshift": "trend",
    "hackernews_showhn": "launch_community",
    "producthunt": "launch_community",
    "openalternative": "product_directory",
    "selfhst_apps": "product_directory",
    "awesome_lists": "curated_list",
    "bestofjs": "trend",
    "libhunt": "product_directory",
    "reddit": "community_discussion",
    "gitlab": "code_hosting",
    "codeberg": "code_hosting",
    "sourceforge": "code_hosting",
    "gitee": "code_hosting",
    "finance_repos": "curated_list",
    "manual": "curated_list",
    "classic": "curated_list",
}
SOURCE_BIASES = {
    "github_search": "基础候选，不额外提高重点推荐优先级。",
    "github_trending": "增加新鲜度，但容易偏技术，需要 project_shape 限制。",
    "trendshift": "增加潜力分和新鲜度分。",
    "hackernews_showhn": "增加创意分和早期项目分。",
    "openalternative": "增加产品型工具倾向，优先补充轻量浏览或经典补课。",
    "selfhst_apps": "增加产品型/自托管应用倾向，注意部署复杂度。",
    "awesome_lists": "增加长期质量信号，适合作为经典补课来源。",
    "bestofjs": "增加 Web App、浏览器插件和开发效率产品倾向。",
    "libhunt": "适合做同类替代项目扩展，不直接主导推荐。",
    "producthunt": "增加产品感和创意分，但必须确认开源仓库。",
    "reddit": "来自社区讨论，作为补充发现信号。",
    "gitlab": "第三方代码托管预留来源。",
    "codeberg": "第三方代码托管预留来源。",
    "sourceforge": "第三方代码托管预留来源。",
    "gitee": "第三方代码托管预留来源。",
    "finance_repos": "投资信息工具候选，用于发现财报、研报、组合管理、数据可视化和信息整理项目。",
    "manual": "用户手动补充候选。",
    "classic": "长期经典项目池。",
}
SOURCE_REASONS = {
    "github_search": "通过 GitHub 搜索发现，用于验证关键词相关性、活跃度和基础质量。",
    "github_trending": "来自 GitHub Trending，代表近期开发者关注度正在上升。",
    "trendshift": "来自趋势观察渠道，适合发现近期增长明显的潜力仓库。",
    "openalternative": "作为商业 SaaS 的开源替代品被发现，更偏产品工具和可改造应用。",
    "selfhst_apps": "来自 Selfh.st / 自托管应用候选，更偏可直接使用的产品型开源应用。",
    "hackernews_showhn": "来自 Show HN 创作者发布，适合发现早期创意产品和新工具。",
    "awesome_lists": "来自人工维护的主题清单，是领域相关性的补充信号。",
    "bestofjs": "来自 JavaScript 趋势渠道，适合发现产品型 Web 工具。",
    "libhunt": "来自开源项目推荐渠道，可补充同类工具发现。",
    "producthunt": "来自产品发布社区，适合发现产品感和创意更强的开源项目。",
    "gitlab": "来自 GitLab 种子预留来源，本轮仅处理其中可解析的 GitHub 仓库链接。",
    "codeberg": "来自 Codeberg 种子预留来源，本轮仅处理其中可解析的 GitHub 仓库链接。",
    "sourceforge": "来自 SourceForge 种子预留来源，本轮仅处理其中可解析的 GitHub 仓库链接。",
    "gitee": "来自 Gitee 种子预留来源，本轮仅处理其中可解析的 GitHub 仓库链接。",
    "finance_repos": "来自投资信息工具种子，用于补充财报解析、研报摘要、组合管理、行情数据和可视化工具。",
    "reddit": "来自社区讨论种子，本轮仅处理其中可解析的 GitHub 仓库链接。",
    "manual": "来自用户手动补充的候选种子，用于保证每日雷达可持续运行。",
    "classic": "来自长期经典项目池，适合在新发现不足时作为经典补课。",
}
SEED_FILES = {
    "manual": "manual_repos.txt", "openalternative": "openalternative_repos.txt",
    "trendshift": "trendshift_repos.txt", "hackernews_showhn": "showhn_repos.txt",
    "selfhst_apps": "selfhst_apps.txt", "awesome_lists": "awesome_lists.txt",
    "bestofjs": "bestofjs_repos.txt", "producthunt": "producthunt_links.txt",
    "finance_repos": "finance_repos.txt",
    "gitlab": "gitlab_repos.txt", "codeberg": "codeberg_repos.txt",
    "sourceforge": "sourceforge_projects.txt", "gitee": "gitee_repos.txt",
    "reddit": "reddit_links.txt",
    "classic": "classic_repos.txt",
}
PAGE_URLS = {
    "github_trending": "https://github.com/trending",
    "trendshift": "https://trendshift.io/",
    "openalternative": "https://openalternative.co/",
}
GITHUB_LINK = re.compile(r"https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", re.I)
GITHUB_RELATIVE_LINK = re.compile(r'href=["\']/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)["\']', re.I)
TRENDING_REPO_LINK = re.compile(r'<h2[^>]*class="[^"]*h3[^"]*"[^>]*>.*?href="/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"', re.I | re.S)


@dataclass
class SourceCollector:
    config: dict
    github: GitHubClient
    root: Path
    diagnostics: dict = field(default_factory=dict)

    def collect(self) -> list[Repository]:
        self.diagnostics = {"failed_sources": [], "source_counts": {}}
        found: list[Repository] = []
        for source, filename in SEED_FILES.items():
            if source == "classic":
                continue
            if source != "manual" and not self.config.get(source, {}).get("enabled", False):
                continue
            links = self._read_links(self.root / "data" / "seeds" / filename)
            self.diagnostics["source_counts"][f"{source}_seeds_links"] = len(links)
            seed_limit = 30 if source in {"openalternative", "selfhst_apps", "awesome_lists", "bestofjs", "producthunt", "finance_repos"} else 12
            repos = self._repositories(links, source, str(self.root / "data" / "seeds" / filename), limit=seed_limit)
            found.extend(repos)
            self.diagnostics["source_counts"][f"{source}_seeds"] = len(repos)
        for source, url in PAGE_URLS.items():
            if self.config.get(source, {}).get("enabled", False):
                repos = self._repositories(self._page_links(url, source), source, url)
                found.extend(repos)
                self.diagnostics["source_counts"][source] = len(repos)
        if self.config.get("hackernews_showhn", {}).get("enabled", False):
            repos = self._repositories(self._showhn_links(), "hackernews_showhn", "https://hn.algolia.com/?q=show%20hn")
            found.extend(repos)
            self.diagnostics["source_counts"]["hackernews_showhn"] = len(repos)
        return found

    def manual_candidates(self) -> list[Repository]:
        return self.collect()

    def seeds_empty(self) -> bool:
        paths = [self.root / "data" / "seeds" / filename for filename in SEED_FILES.values()]
        return not any(self._read_links(path) for path in paths)

    def diagnostics_summary(self) -> dict:
        return self.diagnostics

    def classic_candidates(self, recent: set[str]) -> list[Repository]:
        path = self.root / "data" / "seeds" / "classic_repos.txt"
        links = self._read_links(path)
        self.diagnostics.setdefault("source_counts", {})["classic_seeds_links"] = len(links)
        repos = [repo for repo in self._repositories(links, "classic", str(path), limit=20) if repo.full_name.lower() not in recent]
        self.diagnostics.setdefault("source_counts", {})["classic_seeds"] = len(repos)
        return repos

    @staticmethod
    def _read_links(path: Path) -> list[str]:
        if not path.exists():
            return []
        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]
        links = []
        for line in lines:
            github_links = [f"https://github.com/{owner}/{repo}" for owner, repo in GITHUB_LINK.findall(line)]
            links.extend(github_links or [line])
        return links

    def _page_links(self, url: str, source: str) -> list[str]:
        try:
            response = requests.get(url, headers={"User-Agent": "GitHub-Inspiration-Radar/0.1.1"}, timeout=12)
            response.raise_for_status()
            text = response.text
            if source == "github_trending":
                return [f"https://github.com/{owner}/{repo}" for owner, repo in TRENDING_REPO_LINK.findall(text)][:12]
            return self._extract_links(text)[:12]
        except requests.RequestException:
            self.diagnostics.setdefault("failed_sources", []).append(source)
            return []

    def _showhn_links(self) -> list[str]:
        try:
            response = requests.get(
                "https://hn.algolia.com/api/v1/search_by_date",
                params={"query": "Show HN github", "tags": "story", "hitsPerPage": 30},
                timeout=12,
            )
            response.raise_for_status()
            links = []
            for hit in response.json().get("hits", []):
                links.extend(self._extract_links(" ".join([hit.get("url") or "", hit.get("story_text") or "", hit.get("title") or ""])))
            return links[:12]
        except requests.RequestException:
            self.diagnostics.setdefault("failed_sources", []).append("hackernews_showhn")
            return []

    @staticmethod
    def _extract_links(text: str) -> list[str]:
        links = []
        matches = GITHUB_LINK.findall(text) + GITHUB_RELATIVE_LINK.findall(text)
        for owner, repo in matches:
            if owner.lower() in {"topics", "trending", "collections", "sponsors", "features"}:
                continue
            url = f"https://github.com/{owner}/{repo.removesuffix('.git')}"
            if url not in links:
                links.append(url)
        return links

    def _repositories(self, links: list[str], source: str, source_url: str, limit: int = 12) -> list[Repository]:
        repos = []
        for url in links[:limit]:
            try:
                owner, name = self.github.parse_repo_url(url)
                repo = self.github.get_repository(owner, name)
                if repo:
                    repo.source_type = source
                    repo.source_name = SOURCE_LABELS.get(source, source)
                    repo.source_group = SOURCE_GROUPS.get(source, "code_hosting")
                    repo.source_bias = SOURCE_BIASES.get(source, "")
                    repo.source_url = source_url
                    repo.source_names = [source]
                    repo.discovered_at = datetime.now(timezone.utc).isoformat()
                    repos.append(repo)
            except ValueError:
                continue
        return repos


def merge_candidates(candidates: list[Repository]) -> list[Repository]:
    merged: dict[str, Repository] = {}
    for repo in candidates:
        key = repo.full_name.lower()
        if key not in merged:
            merged[key] = repo
            continue
        current = merged[key]
        for source in repo.source_names:
            if source not in current.source_names:
                current.source_names.append(source)
        if current.source_type == "github_search" and repo.source_type != "github_search":
            current.source_type, current.source_name, current.source_url = repo.source_type, repo.source_name, repo.source_url
            current.source_group, current.source_bias = repo.source_group, repo.source_bias
        current.discovered_at = current.discovered_at or repo.discovered_at
    return list(merged.values())


def apply_source_score(repo: Repository, source_config: dict):
    sources = repo.source_names or [repo.source_type]
    enabled = [s for s in sources if source_config.get(s, {}).get("enabled", True) or s == "manual"]
    repo.source_score = float(sum(SOURCE_POINTS.get(source, 0) for source in enabled) + (5 if len(enabled) > 1 else 0))
    repo.source_score = min(20.0, repo.source_score)
    reasons = [SOURCE_REASONS.get(source, source) for source in enabled]
    if len(enabled) > 1:
        reasons.append(f"同一项目被 {len(enabled)} 个来源同时发现，额外增加可信度。")
    repo.source_reason = " ".join(reasons)
    repo.source_name = SOURCE_LABELS.get(repo.source_type, repo.source_type)
    repo.source_group = SOURCE_GROUPS.get(repo.source_type, repo.source_group or "code_hosting")
    repo.source_bias = SOURCE_BIASES.get(repo.source_type, repo.source_bias or "")
    repo.discovered_at = repo.discovered_at or datetime.now(timezone.utc).isoformat()


def source_labels(repo: Repository) -> str:
    return "、".join(SOURCE_LABELS.get(name, name) for name in repo.source_names)
