from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Repository:
    full_name: str
    html_url: str = ""
    owner: str = ""
    description: str = ""
    stars: int = 0
    forks: int = 0
    language: str = ""
    topics: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    pushed_at: str = ""
    readme_text: str = ""
    homepage: str = ""
    has_demo: bool = False
    archived: bool = False
    fork: bool = False
    category: str = ""
    project_shape: str = ""
    popularity_type: str = "potential"
    source_type: str = "github_search"
    source_group: str = "code_hosting"
    source_bias: str = ""
    source_name: str = "GitHub Search"
    source_url: str = ""
    source_names: list[str] = field(default_factory=lambda: ["github_search"])
    source_score: float = 0
    source_reason: str = ""
    discovered_at: str = ""
    freshness_score: float = 0
    freshness_reason: str = ""
    investment_research_score: float = 0
    recently_unselected: bool = False
    report_section: str = ""
    rule_score: float = 0
    llm_score: float = 0
    final_score: float = 0
    summary_cn: str = ""
    innovation_point: str = ""
    inspiration: str = ""
    adaptation_idea: str = ""
    personal_value: str = ""
    suitable_reason: str = ""
    overinvest_reason: str = ""
    difficulty: str = ""
    risk_note: str = ""
    recommended_action: str = ""
    detailed_report: str = ""
    quick_judgment: str = ""
    is_recommended: bool = False
    llm_success: bool = False
    llm_recommended: bool = True
    llm_recommendation_status: str = "unknown"
    exclusion_reason: str = ""
    is_fallback_recommendation: bool = False
    filter_reason: str = ""
    bookmarked: bool = False

    @classmethod
    def from_github(cls, data: dict[str, Any], popularity_type: str = "potential", source_type: str = "github_search") -> "Repository":
        owner = data.get("owner") or {}
        source_label = "GitHub Search" if source_type == "github_search" else source_type
        return cls(
            full_name=data.get("full_name", ""),
            html_url=data.get("html_url", ""),
            owner=owner.get("login", "") if isinstance(owner, dict) else str(owner),
            description=data.get("description") or "",
            stars=int(data.get("stargazers_count", 0)),
            forks=int(data.get("forks_count", 0)),
            language=data.get("language") or "",
            topics=data.get("topics") or [],
            created_at=data.get("created_at") or "",
            updated_at=data.get("updated_at") or "",
            pushed_at=data.get("pushed_at") or "",
            homepage=data.get("homepage") or "",
            archived=bool(data.get("archived")),
            fork=bool(data.get("fork")),
            popularity_type=popularity_type,
            source_type=source_type,
            source_name=source_label,
            source_url="https://github.com/search" if source_type == "github_search" else "",
            source_names=[source_type],
        )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
