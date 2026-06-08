import base64
import logging
import time
from urllib.parse import urlparse

import requests

from .models import Repository


LOG = logging.getLogger(__name__)


class GitHubClient:
    API = "https://api.github.com"

    def __init__(self, token: str = "", timeout: int = 20):
        self.timeout = timeout
        self.search_limited = False
        self.core_limited = False
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        else:
            print("提示：未配置 GITHUB_TOKEN，仍会运行，但可能较快触发 GitHub API 限流。")

    @staticmethod
    def _rate_limit_wait_seconds(response) -> int:
        reset = response.headers.get("X-RateLimit-Reset")
        if reset and reset.isdigit():
            return max(5, int(reset) - int(time.time()) + 3)
        retry_after = response.headers.get("Retry-After")
        if retry_after and retry_after.isdigit():
            return max(5, int(retry_after) + 3)
        return 65

    def _get(self, path: str, params: dict | None = None, *, limit_key: str = "core") -> dict | None:
        limited = self.search_limited if limit_key == "search" else self.core_limited
        if limited:
            return None
        try:
            response = self.session.get(f"{self.API}{path}", params=params, timeout=self.timeout)
            if response.status_code == 403:
                if limit_key == "search":
                    self.search_limited = True
                else:
                    self.core_limited = True
                return None
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            LOG.warning("GitHub API 请求失败 %s: %s", path, exc)
            return None

    def search(self, query: str, sort: str, per_page: int, popularity_type: str, *, wait_on_limit: bool = False, max_retries: int = 2) -> list[Repository]:
        retries = 0
        if self.search_limited and wait_on_limit:
            self.search_limited = False
        data = self._get("/search/repositories", {"q": query, "sort": sort, "order": "desc", "per_page": per_page}, limit_key="search")
        exhausted = False
        while self.search_limited and wait_on_limit and retries < max_retries:
            retries += 1
            self.search_limited = False
            wait_seconds = 65
            try:
                response = self.session.get(
                    f"{self.API}/search/repositories",
                    params={"q": query, "sort": sort, "order": "desc", "per_page": per_page},
                    timeout=self.timeout,
                )
                if response.status_code == 403:
                    wait_seconds = self._rate_limit_wait_seconds(response)
                    print(f"GitHub Search API 限流，等待 {wait_seconds} 秒后继续...", flush=True)
                    time.sleep(wait_seconds)
                    exhausted = True
                    continue
                response.raise_for_status()
                data = response.json()
                exhausted = False
                break
            except requests.RequestException as exc:
                LOG.warning("GitHub API 搜索重试失败: %s", exc)
                time.sleep(min(30, wait_seconds))
                exhausted = True
        if self.search_limited or exhausted:
            raise RuntimeError("GitHub 搜索 API 已限流，请稍后重试")
        return [Repository.from_github(item, popularity_type, "github_search") for item in (data or {}).get("items", [])]

    def get_repository(self, owner: str, repo: str) -> Repository | None:
        if self.core_limited:
            return None
        data = self._get(f"/repos/{owner}/{repo}")
        return Repository.from_github(data) if data else None

    def get_readme(self, full_name: str) -> str:
        if self.core_limited:
            return ""
        data = self._get(f"/repos/{full_name}/readme")
        if not data:
            return ""
        content = data.get("content", "")
        try:
            return base64.b64decode(content).decode("utf-8", errors="replace")
        except Exception:
            return ""

    @staticmethod
    def parse_repo_url(url: str) -> tuple[str, str]:
        parsed = urlparse(url)
        if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
            raise ValueError("仅支持 github.com 仓库 URL")
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        if len(parts) < 2:
            raise ValueError("仓库 URL 应为 https://github.com/owner/repo")
        return parts[0], parts[1].removesuffix(".git")
