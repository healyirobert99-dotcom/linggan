from datetime import datetime, timezone

from .models import Repository


def searchable_text(repo: Repository, include_readme: bool = True) -> str:
    fields = [repo.full_name, repo.description, " ".join(repo.topics)]
    if include_readme:
        fields.append(repo.readme_text)
    return " ".join(fields).lower()


def keyword_hits(repo: Repository, keywords: list[str], include_readme: bool = True) -> list[str]:
    text = searchable_text(repo, include_readme)
    return [keyword for keyword in keywords if keyword.lower() in text]


def preliminary_filter(repo: Repository, config: dict, recent: set[str]) -> tuple[bool, str]:
    if repo.full_name.lower() in recent:
        return False, "最近已推荐"
    if repo.archived and repo.stars < 5000:
        return False, "已归档且影响力有限"
    if repo.fork and repo.stars < 1000:
        return False, "普通 fork 仓库"
    if not repo.description or len(repo.description.strip()) < 20:
        return False, "描述为空或过短"
    if keyword_hits(repo, config["investment_risk_keywords"], False):
        return False, "命中投资类高风险关键词"
    if keyword_hits(repo, config["negative_keywords"], False):
        return False, "命中负面关键词"
    try:
        pushed = datetime.fromisoformat(repo.pushed_at.replace("Z", "+00:00"))
        if (datetime.now(timezone.utc) - pushed).days > 365:
            return False, "超过一年未更新"
    except ValueError:
        return False, "缺少有效更新时间"
    discovery_sources = {"github_trending", "trendshift", "openalternative", "hackernews_showhn", "manual", "finance_repos"}
    if repo.stars < 30 and not discovery_sources.intersection(repo.source_names):
        return False, "stars 低于潜力项目门槛"
    return True, ""


def readme_filter(repo: Repository, config: dict) -> tuple[bool, str]:
    text = repo.readme_text.strip()
    if len(text) < 100:
        return False, "无 README 或 README 少于 100 字符"
    if keyword_hits(repo, config["investment_risk_keywords"]):
        return False, "README 命中投资类高风险关键词"
    if keyword_hits(repo, config["negative_keywords"]):
        return False, "README 命中负面关键词"
    compact = " ".join(text.lower().split())
    placeholders = ("todo", "work in progress", "wip", "coming soon")
    if len(text) < 400 and any(word in compact for word in placeholders):
        return False, "README 主要是占位内容"
    return True, ""
