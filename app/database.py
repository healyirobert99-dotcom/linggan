from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sqlite3

from .models import Repository


SCHEMA = """
CREATE TABLE IF NOT EXISTS repositories (
 id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT UNIQUE NOT NULL, html_url TEXT, owner TEXT,
 description TEXT, stars INTEGER DEFAULT 0, forks INTEGER DEFAULT 0, language TEXT, topics TEXT,
 created_at TEXT, updated_at TEXT, pushed_at TEXT, homepage TEXT, has_demo INTEGER DEFAULT 0,
 archived INTEGER DEFAULT 0, fork INTEGER DEFAULT 0, readme_text TEXT, rule_score REAL DEFAULT 0,
 llm_score REAL DEFAULT 0, final_score REAL DEFAULT 0, category TEXT, project_shape TEXT, popularity_type TEXT,
 source_type TEXT, source_names TEXT, source_score REAL DEFAULT 0, source_reason TEXT,
 source_group TEXT, source_bias TEXT, source_name TEXT, source_url TEXT, discovered_at TEXT, freshness_score REAL DEFAULT 0,
 freshness_reason TEXT, report_section TEXT,
 investment_research_score REAL DEFAULT 0,
 summary_cn TEXT, innovation_point TEXT, inspiration TEXT, adaptation_idea TEXT, personal_value TEXT,
 suitable_reason TEXT, overinvest_reason TEXT, difficulty TEXT, risk_note TEXT, recommended_action TEXT,
 detailed_report TEXT, quick_judgment TEXT, llm_success INTEGER DEFAULT 0,
 llm_recommendation_status TEXT, is_recommended INTEGER DEFAULT 0,
 bookmarked INTEGER DEFAULT 0,
 last_recommended_at TEXT, created_time TEXT, updated_time TEXT
);
CREATE TABLE IF NOT EXISTS reports (
 id INTEGER PRIMARY KEY AUTOINCREMENT, report_date TEXT NOT NULL, title TEXT, markdown_content TEXT,
 project_count INTEGER DEFAULT 0, hot_count INTEGER DEFAULT 0, potential_count INTEGER DEFAULT 0, created_time TEXT
);
CREATE TABLE IF NOT EXISTS preferences (
 id INTEGER PRIMARY KEY AUTOINCREMENT, category_name TEXT NOT NULL, weight INTEGER DEFAULT 0,
 keywords TEXT, enabled INTEGER DEFAULT 1, updated_time TEXT
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self):
        return sqlite3.connect(self.path)

    def initialize(self):
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(repositories)")}
            for name, sql_type in (
                ("suitable_reason", "TEXT"), ("overinvest_reason", "TEXT"),
                ("project_shape", "TEXT"),
                ("popularity_type", "TEXT"), ("source_names", "TEXT"),
                ("source_score", "REAL DEFAULT 0"), ("source_reason", "TEXT"),
                ("source_group", "TEXT"), ("source_bias", "TEXT"),
                ("source_name", "TEXT"), ("source_url", "TEXT"), ("discovered_at", "TEXT"),
                ("freshness_score", "REAL DEFAULT 0"), ("freshness_reason", "TEXT"), ("report_section", "TEXT"),
                ("investment_research_score", "REAL DEFAULT 0"),
                ("detailed_report", "TEXT"), ("quick_judgment", "TEXT"),
                ("llm_success", "INTEGER DEFAULT 0"), ("llm_recommendation_status", "TEXT"),
                ("bookmarked", "INTEGER DEFAULT 0"),
            ):
                if name not in columns:
                    conn.execute(f"ALTER TABLE repositories ADD COLUMN {name} {sql_type}")
            conn.execute("UPDATE repositories SET popularity_type=source_type WHERE popularity_type IS NULL AND source_type IN ('hot','potential')")
            conn.execute("UPDATE repositories SET source_type='github_search' WHERE source_type IN ('hot','potential') OR source_type IS NULL")
            conn.execute("UPDATE repositories SET source_names='[\"github_search\"]' WHERE source_names IS NULL")

    def recent_repositories(self, days: int) -> set[str]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self.connect() as conn:
            rows = conn.execute("SELECT full_name FROM repositories WHERE last_recommended_at >= ?", (cutoff,)).fetchall()
        return {row[0].lower() for row in rows}

    def recent_unselected(self, days: int) -> set[str]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT full_name FROM repositories WHERE is_recommended = 0 AND updated_time >= ?",
                (cutoff,),
            ).fetchall()
        return {row[0].lower() for row in rows}

    def clear_recommendation_flags(self):
        with self.connect() as conn:
            conn.execute("UPDATE repositories SET is_recommended = 0")

    def save_repository(self, repo: Repository, update_recommended_at: bool = True):
        now = datetime.now(timezone.utc).isoformat()
        recommended_at = now if repo.is_recommended and update_recommended_at else None
        values = repo.as_dict()
        values["topics"] = json.dumps(repo.topics, ensure_ascii=False)
        values["source_names"] = json.dumps(repo.source_names, ensure_ascii=False)
        values["has_demo"] = int(repo.has_demo)
        values["archived"] = int(repo.archived)
        values["fork"] = int(repo.fork)
        values["is_recommended"] = int(repo.is_recommended)
        values["llm_success"] = int(repo.llm_success)
        values["bookmarked"] = int(repo.bookmarked)
        columns = [
            "full_name", "html_url", "owner", "description", "stars", "forks", "language", "topics",
            "created_at", "updated_at", "pushed_at", "homepage", "has_demo", "archived", "fork",
            "readme_text", "rule_score", "llm_score", "final_score", "category", "popularity_type",
            "project_shape",
            "source_type", "source_names", "source_score", "source_reason",
            "source_group", "source_bias", "source_name", "source_url", "discovered_at", "freshness_score", "freshness_reason", "report_section",
            "investment_research_score",
            "summary_cn", "innovation_point", "inspiration", "adaptation_idea", "personal_value",
            "suitable_reason", "overinvest_reason", "difficulty", "risk_note", "recommended_action",
            "detailed_report", "quick_judgment", "llm_success", "llm_recommendation_status", "is_recommended",
            "bookmarked"
        ]
        placeholders = ", ".join("?" for _ in columns)
        updates = ", ".join(f"{c}=excluded.{c}" for c in columns[1:])
        sql = f"""INSERT INTO repositories ({", ".join(columns)}, last_recommended_at, created_time, updated_time)
                  VALUES ({placeholders}, ?, ?, ?)
                  ON CONFLICT(full_name) DO UPDATE SET {updates},
                  last_recommended_at=COALESCE(excluded.last_recommended_at, repositories.last_recommended_at),
                  updated_time=excluded.updated_time"""
        with self.connect() as conn:
            conn.execute(sql, [values[c] for c in columns] + [recommended_at, now, now])

    def reset_recent(self):
        with self.connect() as conn:
            conn.execute("UPDATE repositories SET last_recommended_at = NULL")

    def save_report(self, title: str, content: str, repos: list[Repository]):
        now = datetime.now(timezone.utc).isoformat()
        hot = sum(r.popularity_type == "hot" for r in repos)
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO reports(report_date,title,markdown_content,project_count,hot_count,potential_count,created_time) VALUES(?,?,?,?,?,?,?)",
                (now[:10], title, content, len(repos), hot, len(repos) - hot, now),
            )

    def cached_readme(self, full_name: str, pushed_at: str, ttl_days: int) -> str | None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=ttl_days)).isoformat()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT readme_text, pushed_at FROM repositories WHERE full_name = ? AND updated_time >= ?",
                (full_name, cutoff),
            ).fetchone()
        if not row:
            return None
        cached_text, cached_pushed = row
        if not cached_text:
            return None
        if cached_pushed == pushed_at:
            return cached_text
        return None

    def cached_llm(self, full_name: str, pushed_at: str, ttl_days: int) -> dict | None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=ttl_days)).isoformat()
        with self.connect() as conn:
            row = conn.execute(
                """SELECT summary_cn, innovation_point, inspiration, adaptation_idea, personal_value,
                   suitable_reason, overinvest_reason, difficulty, risk_note, recommended_action,
                   llm_score, detailed_report, quick_judgment, llm_success, llm_recommendation_status, pushed_at
                   FROM repositories WHERE full_name = ? AND updated_time >= ?""",
                (full_name, cutoff),
            ).fetchone()
        if not row:
            return None
        if row[15] != pushed_at:
            return None
        fields = ["summary_cn", "innovation_point", "inspiration", "adaptation_idea", "personal_value",
                  "suitable_reason", "overinvest_reason", "difficulty", "risk_note", "recommended_action",
                  "llm_score", "detailed_report", "quick_judgment", "llm_success", "llm_recommendation_status"]
        return {fields[i]: (row[i] or "") for i in range(len(fields))}

    def toggle_bookmark(self, full_name: str) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT bookmarked FROM repositories WHERE full_name = ?", (full_name,)).fetchone()
            if not row:
                return False
            new_val = 0 if row[0] else 1
            conn.execute("UPDATE repositories SET bookmarked = ? WHERE full_name = ?", (new_val, full_name))
            return bool(new_val)

    def get_bookmarks(self) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                """SELECT full_name, html_url, category, popularity_type, stars, language,
                   quick_judgment, detailed_report, final_score, recommended_action, difficulty,
                   summary_cn, innovation_point, inspiration, adaptation_idea,
                   personal_value, risk_note, description
                   FROM repositories WHERE bookmarked = 1 ORDER BY final_score DESC"""
            ).fetchall()
        fields = ["full_name", "html_url", "category", "popularity_type", "stars", "language",
                  "quick_judgment", "detailed_report", "final_score", "recommended_action", "difficulty",
                  "summary_cn", "innovation_point", "inspiration", "adaptation_idea",
                  "personal_value", "risk_note", "description"]
        return [dict(zip(fields, [(r[i] or "") for i in range(len(fields))])) for r in rows]
