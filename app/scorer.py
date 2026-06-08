from datetime import datetime, timezone
import math
import re

from .models import Repository


HOT_THRESHOLDS = {
    "AI Agent 与工作流工具": 500,
    "创意型小工具": 100,
    "股票投资与信息分析": 200,
    "AI 学习与知识管理": 300,
    "自动化办公与文档处理": 200,
}

FRAMEWORK_TERMS = [
    "framework", "infrastructure", "platform", "fine-tuning", "finetuning", "training",
    "model serving", "distributed", "kubernetes", "gpu", "benchmark", "inference server",
    "orchestration", "deployment", "self-hosted platform",
]
INSPIRATION_TERMS = [
    "browser extension", "web app", "desktop app", "personal tool", "productivity", "dashboard",
    "visualizer", "reader", "summarizer", "bookmark", "rss", "newsletter", "notes", "chat with",
    "research assistant", "report generator", "portfolio tracker", "document qa", "no-code",
    "low-code", "template gallery", "prompt library",
]
HEAVY_TERMS = ["docker", "gpu", "kubernetes", "helm", "cluster", "self-host", "self hosted", "deployment"]
END_USER_TERMS = ["browser extension", "chrome extension", "firefox extension", "desktop app", "web app", "web ui", "gui", "online demo"]
LIBRARY_TERMS = ["framework", "sdk", "library", "api", "infrastructure", "platform", "training", "fine-tuning", "orchestration"]
PRODUCT_TOOL_TERMS = [
    "open source alternative", "saas alternative", "crm", "document signing", "esignature",
    "project management", "knowledge base", "note taking", "photo management", "budgeting",
    "personal finance", "survey", "form builder", "database app", "no-code", "low-code",
]
WEB_APP_TERMS = ["web app", "web ui", "web dashboard", "dashboard", "hosted", "cloud app"]
BROWSER_EXTENSION_TERMS = ["browser extension", "chrome extension", "firefox extension"]
DESKTOP_APP_TERMS = ["desktop app", "desktop application", "electron", "macos app", "windows app", "tray app"]
CONTENT_TOOL_TERMS = [
    "rss", "reader", "read later", "bookmark", "newsletter", "digest", "article",
    "newspaper", "content aggregation", "information filtering", "summarizer", "notes",
]
FINANCE_TOOL_TERMS = [
    "financial dashboard", "portfolio tracker", "stock news aggregator", "earnings call transcript",
    "earnings transcript", "sec filings", "sec filings parser", "financial report analyzer",
    "market data visualization", "research report summarizer", "backtest learning tool",
    "stock data visualization", "financial statement", "stock screener", "stock dashboard",
    "market news", "financial news", "investment research", "research report", "fundamental analysis",
    "company filings", "openbb", "akshare", "tushare", "yfinance", "ghostfolio", "actualbudget",
    "maybe-finance", "财报", "研报", "年报", "公告", "复盘", "看板", "投资组合", "基本面", "行业分析",
    "backtest", "factor model", "quantitative research", "portfolio optimization",
    "risk model", "strategy analysis", "technical analysis research", "market sentiment",
    "valuation model",
]
INVESTMENT_RESEARCH_POSITIVE = {
    "data_source": ["data source", "data provider", "yfinance", "akshare", "tushare", "openbb", "sec", "edgar", "filings", "csv", "dataset", "数据源", "数据接口"],
    "example": ["example", "sample", "screenshot", "demo", "notebook", "chart", "plot", "结果展示", "示例"],
    "backtest": ["backtest", "backtesting", "回测", "historical performance", "walk-forward", "out-of-sample"],
    "methodology": ["methodology", "method", "factor", "model", "fundamental", "valuation", "risk model", "portfolio optimization", "方法论", "因子", "估值", "基本面"],
    "disclaimer": ["disclaimer", "not financial advice", "educational", "research only", "风险提示", "免责声明", "不构成投资建议"],
    "market": ["multi market", "custom universe", "watchlist", "stock list", "portfolio", "a-share", "china market", "可自定义", "股票池", "多市场"],
    "output": ["report", "dashboard", "visualization", "chart", "table", "notebook", "看板", "报告", "图表", "可视化"],
    "review": ["review", "journal", "复盘", "summary", "digest", "note", "analysis report", "研究报告"],
}
INVESTMENT_RESEARCH_RISK = {
    "profit": ["profit guarantee", "guaranteed return", "稳赚", "guaranteed profit", "win rate marketing"],
    "signal": ["buy signal", "sell signal", "paid signal", "trading signals", "signal group", "pump signal", "买卖点承诺"],
    "auto": ["auto trading", "trading bot", "自动下单", "copy trading", "跟单", "live trading"],
    "crypto": ["crypto trader", "forex bot", "binance futures", "perpetual futures"],
    "unclear": ["black box", "secret strategy", "proprietary signal", "数据来源不明"],
    "marketing": ["limited time offer", "join vip", "telegram group", "discord signal", "实盘收益诱导"],
}
AI_CAPABILITY_TERMS = [
    "ocr", "speech recognition", "speech-to-text", "speech to text", "asr", "tts",
    "token compression", "token optimizer", "context compression", "image recognition",
    "model", "embedding", "reranker", "transcription engine",
]
DEVELOPER_TOOL_TERMS = [
    "developer tool", "cli", "command line", "code review", "coding assistant", "sdk",
    "api", "debug", "testing", "terminal", "devtool",
]
INFRA_LIBRARY_TERMS = [
    "framework", "infrastructure", "library", "runtime", "binding", "kubernetes",
    "orchestration", "deployment", "model serving", "inference server", "distributed",
]

CATEGORY_MAPPINGS: list[tuple[list[str], str]] = [
    (["open-code-review", "code review", "ai code review", "review code", "code reviewer"],
     "AI Agent 与工作流工具 / AI 编码助手 / 代码审查工具"),
    (["vibevoice", "speech to text", "speech-to-text", "audio transcription", "transcription",
      " asr ", " tts ", "voice model", "audio processing", "speaker diarization"],
     "AI 学习与知识管理 / 语音转写与音频处理工具"),
    (["deepbot", "automation assistant", "automated assistant", "ai automation assistant",
      "desktop agent", "computer control", "tool calling agent"],
     "AI Agent 与工作流工具 / 自动化助手"),
    (["superpowers", "vibe coding workflow", "vibe coding", "ai coding workflow", "coding workflow"],
     "AI Agent 与工作流工具 / AI 编码助手 / vibe coding 工作流"),
    (["rss", "newspaper", "news", "article", "reading", "personalized feed", "content aggregation",
      "information filtering", "crawler", "scraper", "digest", "newsletter", "feed", "feeds"],
     "AI 学习与知识管理 / 信息聚合工具"),
    (["deepseek", "coding agent", "terminal assistant", "ai coding", "autonomous coding",
      "code editing", "command line ai", "cli assistant", "coding assistant", "code review",
      "ai code review", "review code", "code reviewer", "code agent"],
     "AI Agent 与工作流工具 / AI 编码助手"),
    (["lean", "formal verification", "theorem proving", "verified algorithm", "polygon intersection",
      "compiler", "runtime", "sdk", "binding", "bindings"],
     "技术库 / 其他"),
    (["open source alternative", "docusign alternative", "electronic signature", "document signing", "esignature", "sign documents"], "自动化办公与文档处理"),
    (["documenso", "paperless", "document workflow", "contract management", "document automation"], "自动化办公与文档处理"),
    (["meeting assistant", "meeting notes", "transcription", "transcribe", "voice notes", "local ai assistant", "desktop ai", "personal ai"], "创意型小工具"),
    (["bookmark manager", "rss reader", "feed reader", "newsletter reader", "read later", "pocket alternative"], "创意型小工具"),
    (["financial dashboard", "portfolio tracker", "stock news aggregator", "earnings call transcript",
      "earnings transcript", "sec filings", "annual report", "financial statement", "stock screener",
      "stock dashboard", "market news", "financial news", "investment research", "research report",
      "stock data visualization", "fundamental analysis", "company filings", "openbb", "akshare",
      "tushare", "yfinance", "ghostfolio", "actualbudget", "maybe-finance", "financial terminal",
      "tradingview", "财报", "研报", "年报", "公告", "复盘", "看板", "投资组合", "基本面", "行业分析"],
     "股票投资与信息分析"),
    (["document qa", "chat with pdf", "chat with documents", "knowledge base", "rag", "research assistant", "paper reader"], "AI 学习与知识管理"),
    (["prompt library", "prompt manager", "prompt template", "ai prompt", "prompt engineering"], "AI 学习与知识管理"),
    (["wasm", "runtime", "swift binding", "developer library", "sdk", "api client", "middleware", "serialization"], "技术库 / 其他"),
]


def _text(repo: Repository) -> str:
    return " ".join([repo.full_name, repo.description, " ".join(repo.topics), repo.readme_text]).lower()


def _hits(text: str, terms: list[str]) -> list[str]:
    return [term for term in terms if term in text]


def _age_days(value: str) -> int:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(value.replace("Z", "+00:00"))).days
    except (ValueError, AttributeError):
        return 9999


def _freshness_score(repo: Repository) -> tuple[int, str]:
    score = 0
    reasons = []
    if _age_days(repo.pushed_at) <= 30:
        score += 5
        reasons.append("30 天内仍在更新")
    if _age_days(repo.created_at) <= 90:
        score += 5
        reasons.append("90 天内创建")
    source_points = {"trendshift": 8, "hackernews_showhn": 10, "github_trending": 5}
    for source, points in source_points.items():
        if source in repo.source_names:
            score += points
            reasons.append(f"来自 {source}")
    if repo.recently_unselected:
        score -= 5
        reasons.append("最近 7 天进入过未入选")
    return max(-5, min(15, score)), "；".join(reasons) or "成熟项目，近期无额外新鲜度信号"


def match_category(repo: Repository, preferences: list[dict]) -> tuple[str, dict, int]:
    fields = {
        "name": repo.full_name.lower(),
        "description": repo.description.lower(),
        "topics": " ".join(repo.topics).lower(),
        "readme": repo.readme_text.lower(),
    }
    best = ("其他", {}, 0)
    for pref in preferences:
        hits = 0
        for keyword in pref["keywords"]:
            key = keyword.lower()
            hits += 10 if key in fields["name"] else 0
            hits += 8 if key in fields["description"] else 0
            hits += 8 if key in fields["topics"] else 0
            hits += 4 if key in fields["readme"] else 0
        weighted = hits * (pref.get("weight", 1) / 30)
        if weighted > best[2]:
            best = (pref["name"], pref, int(weighted))
    return best


def _user_friendly_score(repo: Repository, text: str) -> int:
    score = 0
    score += 4 if repo.homepage else 0
    score += 4 if _hits(text, END_USER_TERMS) else 0
    score += 3 if re.search(r"!\[|<img|screenshot|\.gif", repo.readme_text.lower()) else 0

    install_lines = [
        line for line in repo.readme_text.lower().splitlines()
        if re.match(r"^\s*(\d+[\.\)]|[-*])\s+", line) and any(x in line for x in ("install", "run", "start", "download", "open"))
    ]
    score += 2 if 0 < len(install_lines) <= 3 else 0
    score -= 4 if len(_hits(text, HEAVY_TERMS)) >= 2 else 0
    if _hits(text, LIBRARY_TERMS) and not _hits(text, END_USER_TERMS):
        score -= 4
    return max(0, min(15, score))


def _is_investment_related(repo: Repository, text: str) -> bool:
    return (
        "finance_repos" in repo.source_names
        or "股票投资" in (repo.category or "")
        or any(term in text for term in FINANCE_TOOL_TERMS)
    )


def _investment_research_score(repo: Repository, text: str, readme_lower: str) -> int:
    if not _is_investment_related(repo, text):
        repo.investment_research_score = 0
        return 0
    score = 0
    if any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["data_source"]):
        score += 5
    if any(term in readme_lower for term in INVESTMENT_RESEARCH_POSITIVE["example"]) or repo.has_demo:
        score += 5
    has_backtest = any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["backtest"])
    exaggerated = any(term in text for term in INVESTMENT_RESEARCH_RISK["profit"])
    if has_backtest and not exaggerated:
        score += 5
    if any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["methodology"]):
        score += 5
    if any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["disclaimer"]):
        score += 5
    if any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["market"]):
        score += 3
    if any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["output"]):
        score += 5
    if any(term in text for term in INVESTMENT_RESEARCH_POSITIVE["review"]):
        score += 5

    if any(term in text for term in INVESTMENT_RESEARCH_RISK["profit"]):
        score -= 20
    if any(term in text for term in INVESTMENT_RESEARCH_RISK["signal"]) or any(term in text for term in INVESTMENT_RESEARCH_RISK["auto"]):
        score -= 20
    if any(term in text for term in INVESTMENT_RESEARCH_RISK["crypto"]):
        score -= 15
    data_terms = INVESTMENT_RESEARCH_POSITIVE["data_source"]
    if any(term in text for term in ("backtest", "factor", "strategy", "quant", "回测", "策略")) and not any(term in text for term in data_terms):
        score -= 10
    if any(term in text for term in INVESTMENT_RESEARCH_RISK["unclear"]):
        score -= 15
    if any(term in text for term in INVESTMENT_RESEARCH_RISK["marketing"]):
        score -= 15
    repo.investment_research_score = float(max(-30, min(25, score)))
    return int(repo.investment_research_score)


def _map_category_from_readme(repo: Repository) -> str | None:
    """Map '其他' to a proper category based on README/description/topics keywords."""
    text = " ".join([repo.full_name.lower(), repo.description.lower(), " ".join(repo.topics).lower(), repo.readme_text.lower()[:3000]])
    for keywords, category in CATEGORY_MAPPINGS:
        if any(keyword in text for keyword in keywords):
            return category
    return None


def detect_project_shape(repo: Repository) -> str:
    text = _text(repo)
    name = repo.full_name.lower()
    category = repo.category or ""
    if "finance_repos" in repo.source_names:
        return "finance_tool"
    if name == "screenpipe/screenpipe":
        return "desktop_app"
    if name in {"chopratejas/headroom", "paddlepaddle/paddleocr"}:
        return "ai_capability"
    if "token compression" in text or "token optimizer" in text or "context compression" in text:
        return "ai_capability"
    if any(term in text for term in BROWSER_EXTENSION_TERMS):
        return "browser_extension"
    if any(term in text for term in DESKTOP_APP_TERMS):
        return "desktop_app"
    if any(term in text for term in FINANCE_TOOL_TERMS) or "股票投资" in category:
        return "finance_tool"
    if any(term in text for term in CONTENT_TOOL_TERMS) or "信息聚合" in category:
        return "content_tool"
    if any(term in text for term in PRODUCT_TOOL_TERMS) or "openalternative" in repo.source_names or "selfhst_apps" in repo.source_names:
        return "product_tool"
    if any(term in text for term in AI_CAPABILITY_TERMS):
        return "ai_capability"
    if any(term in text for term in WEB_APP_TERMS) or repo.homepage:
        return "web_app"
    if any(term in text for term in INFRA_LIBRARY_TERMS) or category == "技术库 / 其他":
        return "infra_library"
    if any(term in text for term in DEVELOPER_TOOL_TERMS) or "编码助手" in category:
        return "developer_tool"
    return "product_tool" if repo.has_demo else "developer_tool"


def score_repository(repo: Repository, preferences: list[dict]) -> float:
    category, _, match_score = match_category(repo, preferences)
    mapped = _map_category_from_readme(repo)
    if mapped:
        category = mapped
    if "finance_repos" in repo.source_names and category == "其他":
        category = "股票投资与信息分析"
    repo.category = category
    match_score = min(30, match_score)
    text = _text(repo)
    readme_lower = repo.readme_text.lower()

    age = _age_days(repo.pushed_at)
    activity = 15 if age <= 30 else 12 if age <= 90 else 8 if age <= 180 else 4 if age <= 365 else 0

    length = len(repo.readme_text)
    readme = 10 if length >= 3000 else 8 if length >= 1000 else 5 if length >= 300 else 2
    readme = min(10, readme + sum(word in readme_lower for word in ("usage", "install", "demo", "example", "quickstart", "screenshot")))

    repo.has_demo = bool(repo.homepage or re.search(r"!\[|<img|screenshot|\.gif", readme_lower))
    repo.project_shape = detect_project_shape(repo)
    practical = min(10, (4 if repo.homepage else 0) + (3 if repo.has_demo else 0) + (3 if any(x in readme_lower for x in ("usage", "quickstart")) else 0))
    user_friendly = _user_friendly_score(repo, text)

    # Scale is deliberately capped: popularity is evidence, not recommendation value.
    scale = min(20, round(min(14, math.log10(max(repo.stars, 1)) * 4) + min(6, math.log10(max(repo.forks, 1)) * 2)))

    framework_hits = _hits(text, FRAMEWORK_TERMS)
    framework_penalty = 10 if len(framework_hits) >= 3 else 5 if framework_hits else 0
    if len(_hits(text, HEAVY_TERMS)) >= 2:
        framework_penalty += 5
    if framework_penalty and (repo.homepage or repo.has_demo or _hits(text, END_USER_TERMS)):
        framework_penalty = math.ceil(framework_penalty / 2)

    inspiration_hits = _hits(text, INSPIRATION_TERMS)
    inspiration_bonus = 10 if len(inspiration_hits) >= 3 else 5 if inspiration_hits else 0
    if inspiration_hits and (repo.homepage or repo.has_demo):
        inspiration_bonus += 5
    inspiration_bonus = min(15, inspiration_bonus)

    general_penalty = 0
    if repo.stars > 50000:
        general_penalty += 5
    if any(x in repo.full_name.lower() for x in ("starter", "template", "boilerplate")):
        general_penalty += 5
    if any(x in repo.full_name.lower() for x in ("awesome", "list", "collection")):
        general_penalty += 10
    if any(x in repo.full_name.lower() for x in ("test-pages", "test-suite", "fixtures", "fixture")):
        general_penalty += 30
    elif any(x in repo.full_name.lower() for x in ("examples", "sample", "demo-only")):
        general_penalty += 15
    if not any(x in readme_lower for x in ("demo", "usage", "example", "quickstart")):
        general_penalty += 5

    potential = (
        (30 <= repo.stars <= 1000 and _age_days(repo.pushed_at) <= 90)
        or "trendshift" in repo.source_names
        or "hackernews_showhn" in repo.source_names
        or ("openalternative" in repo.source_names and repo.stars < 3000)
        or (_age_days(repo.created_at) <= 180 and len(repo.readme_text) >= 400)
        or (repo.source_score >= 8 and repo.stars < 10000)
    )
    repo.popularity_type = "potential" if potential else "hot"
    repo.freshness_score, repo.freshness_reason = _freshness_score(repo)
    investment_research = _investment_research_score(repo, text, readme_lower)
    raw = match_score + activity + readme + practical + user_friendly + scale + inspiration_bonus + repo.source_score + repo.freshness_score + investment_research - framework_penalty - general_penalty
    repo.rule_score = float(max(0, min(100, raw)))
    return repo.rule_score
