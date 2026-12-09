"""Forges (GitHub, GitLab): shortcuts, metadata, remote repositories, file trees.

Only the standard library is used (urllib). Tokens come from the identity profiles
(`token_cmd` / `token_env`) or GITHUB_TOKEN / GH_TOKEN / GITLAB_TOKEN.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional

from omg.core.exceptions import OmgException
from omg.services.profiles import normalize_remote

SHORTCUTS = {"gh": "github.com", "gl": "gitlab.com", "cb": "codeberg.org", "bb": "bitbucket.org"}
TIMEOUT = 6


@dataclass
class RemoteRef:
    url: str
    host: str = ""
    owner: str = ""
    name: str = ""

    @property
    def path(self) -> str:
        return f"{self.owner}/{self.name}" if self.owner else self.name


class ForgeError(OmgException):
    pass


# --------------------------------------------------------------------------- #
# http
# --------------------------------------------------------------------------- #
class Http:
    def __init__(self, token: str = "", auth_header: str = "Authorization", auth_prefix: str = "Bearer "):
        self.token = token
        self.auth_header = auth_header
        self.auth_prefix = auth_prefix

    def request(self, url: str, accept: str = "application/json"):
        headers = {"Accept": accept, "User-Agent": "omg-cli"}
        if self.token:
            headers[self.auth_header] = f"{self.auth_prefix}{self.token}"
        try:
            response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT)
            return response.read(), dict(response.headers)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise ForgeError(f"not found: {url}")
            if error.code in (401, 403):
                raise ForgeError(f"access refused ({error.code}) by {urllib.parse.urlsplit(url).netloc}: "
                                 f"a token may be missing (see `omg profile`)")
            raise ForgeError(f"{error.code} from {url}")
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ForgeError(f"{urllib.parse.urlsplit(url).netloc} is unreachable: {getattr(error, 'reason', error)}")

    def get_json(self, url: str):
        body, headers = self.request(url)
        return json.loads(body.decode("utf-8") or "null"), headers

    def get_bytes(self, url: str, accept: str = "application/octet-stream") -> bytes:
        return self.request(url, accept)[0]


def _last_page(headers: dict, fallback: int) -> int:
    link = headers.get("Link") or headers.get("link") or ""
    match = re.search(r'[?&]page=(\d+)[^>]*>;\s*rel="last"', link)
    return int(match.group(1)) if match else fallback


# --------------------------------------------------------------------------- #
# forges
# --------------------------------------------------------------------------- #
class GitHub:
    name, icon = "GitHub", "github"

    def __init__(self, host: str = "github.com", token: str = ""):
        self.host = host
        self.api = "https://api.github.com" if host == "github.com" else f"https://{host}/api/v3"
        self.http = Http(token)

    def summary(self, path: str) -> dict:
        repo, _ = self.http.get_json(f"{self.api}/repos/{path}")
        pulls, headers = self.http.get_json(f"{self.api}/repos/{path}/pulls?state=open&per_page=1")
        open_prs = _last_page(headers, len(pulls))
        try:
            release, _ = self.http.get_json(f"{self.api}/repos/{path}/releases/latest")
            latest = release.get("tag_name", "")
        except ForgeError:
            latest = ""
        return {"forge": self.name, "icon": self.icon, "description": repo.get("description") or "",
                "stars": repo.get("stargazers_count", 0), "open_pull_requests": open_prs,
                "open_issues": max(0, repo.get("open_issues_count", 0) - open_prs), "latest_release": latest,
                "default_branch": repo.get("default_branch", ""), "archived": repo.get("archived", False),
                "web_url": repo.get("html_url", "")}

    def list_repositories(self, owner: str) -> List[dict]:
        repos = []
        for kind in ("orgs", "users"):
            try:
                page = 1
                while True:
                    batch, _ = self.http.get_json(f"{self.api}/{kind}/{owner}/repos?per_page=100&page={page}&sort=pushed")
                    repos += batch
                    if len(batch) < 100:
                        break
                    page += 1
                break
            except ForgeError as error:
                if "not found" not in str(error) or kind == "users":
                    raise
        return [{"name": r["name"], "path": r["full_name"], "ssh_url": r.get("ssh_url", ""),
                 "https_url": r.get("clone_url", ""), "description": r.get("description") or "",
                 "archived": r.get("archived", False), "fork": r.get("fork", False),
                 "pushed_at": r.get("pushed_at", ""), "stars": r.get("stargazers_count", 0)} for r in repos]

    def tree(self, path: str, ref: str) -> List[dict]:
        data, _ = self.http.get_json(f"{self.api}/repos/{path}/git/trees/{urllib.parse.quote(ref)}?recursive=1")
        return [{"path": e["path"], "type": "tree" if e["type"] == "tree" else "blob", "size": e.get("size", 0),
                 "sha": e["sha"]} for e in data.get("tree", [])]

    def blob(self, path: str, sha: str) -> bytes:
        return self.http.get_bytes(f"{self.api}/repos/{path}/git/blobs/{sha}", accept="application/vnd.github.raw")


class GitLab:
    name, icon = "GitLab", "gitlab"

    def __init__(self, host: str = "gitlab.com", token: str = ""):
        self.host = host
        self.api = f"https://{host}/api/v4"
        self.http = Http(token, auth_header="PRIVATE-TOKEN", auth_prefix="")

    @staticmethod
    def _id(path: str) -> str:
        return urllib.parse.quote(path, safe="")

    def summary(self, path: str) -> dict:
        project, _ = self.http.get_json(f"{self.api}/projects/{self._id(path)}")
        mrs, headers = self.http.get_json(f"{self.api}/projects/{self._id(path)}/merge_requests?state=opened&per_page=1")
        releases, _ = self.http.get_json(f"{self.api}/projects/{self._id(path)}/releases?per_page=1")
        return {"forge": self.name, "icon": self.icon, "description": project.get("description") or "",
                "stars": project.get("star_count", 0),
                "open_pull_requests": int(headers.get("X-Total") or headers.get("x-total") or len(mrs)),
                "open_issues": project.get("open_issues_count", 0),
                "latest_release": releases[0]["tag_name"] if releases else "",
                "default_branch": project.get("default_branch", ""), "archived": project.get("archived", False),
                "web_url": project.get("web_url", "")}

    def list_repositories(self, owner: str) -> List[dict]:
        try:
            projects, _ = self.http.get_json(f"{self.api}/groups/{self._id(owner)}/projects?include_subgroups=true&per_page=100")
        except ForgeError:
            projects, _ = self.http.get_json(f"{self.api}/users/{self._id(owner)}/projects?per_page=100")
        return [{"name": p["path"], "path": p["path_with_namespace"], "ssh_url": p.get("ssh_url_to_repo", ""),
                 "https_url": p.get("http_url_to_repo", ""), "description": p.get("description") or "",
                 "archived": p.get("archived", False), "fork": "forked_from_project" in p,
                 "pushed_at": p.get("last_activity_at", ""), "stars": p.get("star_count", 0)} for p in projects]

    def tree(self, path: str, ref: str) -> List[dict]:
        entries, page = [], 1
        while True:
            batch, headers = self.http.get_json(f"{self.api}/projects/{self._id(path)}/repository/tree?recursive=true"
                                                f"&per_page=100&page={page}&ref={urllib.parse.quote(ref)}")
            entries += [{"path": e["path"], "type": e["type"], "size": 0, "sha": e["id"]} for e in batch]
            if len(batch) < 100:
                return entries
            page += 1

    def blob(self, path: str, sha: str) -> bytes:
        return self.http.get_bytes(f"{self.api}/projects/{self._id(path)}/repository/blobs/{sha}/raw")


FORGES = {"github.com": GitHub, "gitlab.com": GitLab}


# --------------------------------------------------------------------------- #
class ForgeService:
    def __init__(self, profiles):
        self.profiles = profiles

    @staticmethod
    def parse(url: str) -> RemoteRef:
        normalized = normalize_remote(url)
        if not normalized:
            name = url.rstrip("/").split("/")[-1].removesuffix(".git") or "repository"
            return RemoteRef(url, name=name)
        host, _, rest = normalized.partition("/")
        owner, _, name = rest.rpartition("/")
        return RemoteRef(url, host, owner, name)

    def expand(self, spec: str, protocol: str = None) -> RemoteRef:
        """gh:owner/repo, gl:group/sub/repo, owner/repo -> RemoteRef with a clone url."""
        import omg.core.config as config
        protocol = protocol or config.get_config("clone-protocol") or "ssh"
        match = re.match(r"^([a-z]{2}):([\w.-]+(?:/[\w.-]+)+)$", spec)
        if match and match.group(1) in SHORTCUTS:
            host, path = SHORTCUTS[match.group(1)], match.group(2)
        elif re.match(r"^[\w.-]+/[\w.-]+$", spec) and not spec.startswith(".") and "." not in spec.split("/")[0]:
            host, path = "github.com", spec
        else:
            return self.parse(spec)
        path = path.removesuffix(".git")
        url = f"git@{host}:{path}.git" if protocol == "ssh" else f"https://{host}/{path}.git"
        owner, _, name = path.rpartition("/")
        return RemoteRef(url, host, owner, name)

    def forge_for(self, host: str, alias: Optional[str] = None):
        forge_class = FORGES.get(host)
        if forge_class is None:
            if host.startswith("gitlab."):
                forge_class = GitLab
            elif host.startswith("github."):
                forge_class = GitHub
            else:
                raise ForgeError(f"{host or 'this remote'} is not a supported forge (GitHub, GitLab)")
        return forge_class(host, self.profiles.token_for(host, alias))

    def repository_summary(self, origin: str, alias: Optional[str] = None) -> Optional[dict]:
        """Best effort: None when the forge is unknown or unreachable."""
        ref = self.parse(origin)
        try:
            return self.forge_for(ref.host, alias).summary(ref.path)
        except ForgeError:
            return None

    def list_remote(self, spec: str) -> tuple:
        """'gh:acme' or 'gitlab.com/group' -> (forge, owner, repositories)."""
        match = re.match(r"^(?:([a-z]{2}):|([\w.-]+\.[a-z]+)/)?([\w.-]+(?:/[\w.-]+)*)$", spec)
        if not match:
            raise ForgeError(f"'{spec}' is not an owner (examples: gh:acme, gl:group, gitlab.example.com/group)")
        host = SHORTCUTS.get(match.group(1) or "", match.group(2) or "github.com")
        forge = self.forge_for(host)
        return forge, match.group(3), forge.list_repositories(match.group(3))
