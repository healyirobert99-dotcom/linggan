from copy import deepcopy
from pathlib import Path
import os

import yaml
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent.parent

DEFAULT_CONFIG = {
    "github": {
        "token": "", "per_page": 20, "max_raw_candidates": 120, "max_filtered_candidates": 30,
        "max_llm_candidates": 15, "max_search_keywords_per_category": 5,
        "search_delay_seconds": 3, "search_wait_on_limit": True, "search_max_retries": 5,
    },
    "mode_presets": {
        "fast": {"max_raw_candidates": 40, "max_filtered_candidates": 12, "max_llm_candidates": 5},
        "normal": {"max_raw_candidates": 80, "max_filtered_candidates": 30, "max_llm_candidates": 12},
        "deep": {"max_raw_candidates": 150, "max_filtered_candidates": 40, "max_llm_candidates": 15},
    },
    "cache": {"readme_ttl_days": 7, "llm_ttl_days": 7},
    "llm": {"provider": "openai_compatible", "api_key": "", "base_url": "", "model": "", "max_readme_chars": 12000},
    "recommendation": {"max_projects": 12, "focus_limit": 3, "inspiration_limit": 7, "finance_limit": 2, "classic_limit": 2, "report_browse_limit": 12, "hot_ratio": 0.5, "potential_ratio": 0.5, "min_rule_score": 60, "min_final_score": 70},
    "dedup": {"exclude_recent_days": 30, "unselected_penalty_days": 7},
    "reports": {"generate_html": False},
    "runtime": {"debug_mode": False},
    "sources": {
        "github_search": {"enabled": True, "weight": 35},
        "github_trending": {"enabled": True, "weight": 10},
        "trendshift": {"enabled": True, "weight": 20},
        "openalternative": {"enabled": True, "weight": 20},
        "hackernews_showhn": {"enabled": True, "weight": 15},
        "selfhst_apps": {"enabled": True, "weight": 18},
        "awesome_lists": {"enabled": True, "weight": 10},
        "bestofjs": {"enabled": True, "weight": 10},
        "libhunt": {"enabled": False, "weight": 10},
        "producthunt": {"enabled": True, "weight": 12},
        "finance_repos": {"enabled": True, "weight": 12},
        "gitlab": {"enabled": False, "weight": 5},
        "codeberg": {"enabled": False, "weight": 5},
        "sourceforge": {"enabled": False, "weight": 5},
        "gitee": {"enabled": False, "weight": 5},
        "reddit": {"enabled": False, "weight": 5},
    },
    "preferences": [
        {"name": "AI Agent 与工作流工具", "weight": 20, "keywords": ["ai assistant", "personal ai assistant", "browser agent", "ai workflow", "local ai assistant"]},
        {"name": "创意型小工具", "weight": 30, "keywords": ["browser extension", "personal productivity", "personal dashboard", "ai tool", "side project", "indie app", "bookmark manager", "rss reader", "newsletter", "summarizer"]},
        {"name": "股票投资与信息分析", "weight": 20, "keywords": ["financial dashboard", "portfolio tracker", "earnings transcript", "earnings call", "SEC filings", "annual report", "financial statement", "stock screener", "stock dashboard", "market news", "financial news", "investment research", "research report", "stock data visualization", "fundamental analysis", "company filings", "openbb", "akshare", "tushare", "yfinance"]},
        {"name": "AI 学习与知识管理", "weight": 20, "keywords": ["chat with documents", "document qa", "knowledge base", "ai notes", "prompt library", "llm eval", "research assistant", "paper reader"]},
        {"name": "自动化办公与文档处理", "weight": 10, "keywords": ["document automation", "pdf extraction", "ocr tool", "excel automation", "file processing"]},
    ],
    "negative_keywords": ["crypto token", "erc20", "nft marketplace", "airdrop", "mining pool", "pump and dump", "casino", "betting", "gambling", "malware", "phishing"],
    "investment_risk_keywords": ["trading bot", "auto trading", "crypto trader", "forex bot", "profit guarantee", "guaranteed return", "win rate marketing", "pump signal", "signal group", "paid signal", "trading signals", "copy trading", "live trading signal", "high frequency trading", "buy signal", "sell signal", "ai stock prediction with trading advice", "跟单", "实盘收益诱导", "买卖点承诺", "自动下单工具", "稳赚"],
}


def _merge(base: dict, override: dict) -> dict:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(root: Path = ROOT) -> dict:
    load_dotenv(root / ".env", override=True)
    path = root / "config.yaml"
    loaded = {}
    if path.exists():
        with path.open("r", encoding="utf-8") as handle:
            loaded = yaml.safe_load(handle) or {}
    config = _merge(DEFAULT_CONFIG, loaded)
    config["github"]["token"] = os.getenv("GITHUB_TOKEN") or config["github"].get("token", "")
    config["llm"]["api_key"] = os.getenv("LLM_API_KEY") or config["llm"].get("api_key", "")
    config["llm"]["base_url"] = os.getenv("LLM_BASE_URL") or config["llm"].get("base_url", "")
    config["llm"]["model"] = os.getenv("LLM_MODEL") or config["llm"].get("model", "")
    return config


def initialize_files(root: Path = ROOT) -> list[str]:
    created = []
    for directory in ("data", "data/seeds", "reports", "sources"):
        path = root / directory
        if not path.exists():
            path.mkdir(parents=True)
            created.append(f"创建目录 {directory}/")
    config_path = root / "config.yaml"
    if not config_path.exists():
        config_path.write_text(yaml.safe_dump(DEFAULT_CONFIG, allow_unicode=True, sort_keys=False), encoding="utf-8")
        created.append("创建 config.yaml")
    env_path = root / ".env.example"
    if not env_path.exists():
        env_path.write_text("GITHUB_TOKEN=\nLLM_API_KEY=\nLLM_BASE_URL=\nLLM_MODEL=\n", encoding="utf-8")
        created.append("创建 .env.example")
    for filename in (
        "manual_repos.txt", "openalternative_repos.txt", "trendshift_repos.txt", "showhn_repos.txt",
        "classic_repos.txt", "selfhst_apps.txt", "awesome_lists.txt", "bestofjs_repos.txt",
        "producthunt_links.txt", "finance_repos.txt", "gitlab_repos.txt", "codeberg_repos.txt", "sourceforge_projects.txt",
        "gitee_repos.txt", "reddit_links.txt",
    ):
        source_path = root / "data" / "seeds" / filename
        if not source_path.exists():
            source_path.write_text("# 每行填写一个 GitHub 仓库链接。\n", encoding="utf-8")
            created.append(f"创建 data/seeds/{filename}")
    return created
