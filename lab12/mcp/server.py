"""Read the Bike API diff and CI configuration at the exact head reviewed by n8n."""
import re
import ssl
import sys
from pathlib import Path
from urllib.parse import quote

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

PROJECT = "https://gitlab.lab10/api/v4/projects/root%2Fchainwise-bike-api"
MAIN = "lab-10/service/cmd/bike-api/main.go"
CI = "lab-10/.gitlab-ci.yml"
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
role = sys.argv[1]
server = FastMCP(f"chainwise-{role}", host="0.0.0.0", stateless_http=True, json_response=True)
gitlab = httpx.Client(
    base_url=PROJECT, timeout=12,
    verify=ssl.create_default_context(cafile="/run/chainwise-gitlab/ca.crt"),
    headers={"PRIVATE-TOKEN": Path("/run/chainwise-gitlab/token").read_text().strip()},
)


def read(path, **params):
    response = gitlab.get(path, params=params)
    response.raise_for_status()
    return response.json()


def head(mr):
    if not re.fullmatch(r"[1-9][0-9]{0,7}", mr):
        raise ValueError("Invalid merge request")
    item = read(f"/merge_requests/{mr}")
    if item["state"] != "opened" or item["target_branch"] != "main" or item["source_project_id"] != item["target_project_id"]:
        raise ValueError("Expected an open, same-project merge request to main")
    return item["sha"]


def lines(path, sha):
    response = gitlab.get("/repository/files/" + quote(path, safe="") + "/raw", params={"ref": sha})
    response.raise_for_status()
    return enumerate(response.text.splitlines(), 1)


if role == "repository":
    @server.tool(annotations=READ)
    def get_mr_diff(mr: str) -> dict:
        """Read changed lines of the Bike API router, tests and CI file for a merge request."""
        sha = head(mr)
        diffs = read(f"/merge_requests/{mr}/diffs", per_page=100)
        paths = {MAIN, MAIN.replace("main.go","main_test.go"), CI}
        changes = [{"file": d["new_path"], "lines": [
            row[:240] for row in d["diff"].splitlines() if row.startswith(("+", "-"))
            and not re.search(r"token|password|secret|authorization|private.key", row, re.I)
        ][:30]} for d in diffs if d["new_path"] in paths]
        if sha != head(mr):
            raise ValueError("Head changed during review")
        return {"sha": sha, "changes": changes}

    @server.tool(annotations=READ)
    def get_routes(mr: str) -> dict:
        """Read the HTTP routes registered by the Go service at the merge request head."""
        sha = head(mr)
        routes = []
        for number, row in lines(MAIN, sha):
            match = re.search(r'mux\.Handle(?:Func)?\("([^"]+)",\s*(\w+)', row)
            if match:
                routes.append({"path": match[1], "handler": match[2], "line": number})
        return {"sha": sha, "file": MAIN, "routes": routes}
elif role == "quality":
    @server.tool(annotations=READ)
    def get_smoke_checks(mr: str) -> dict:
        """Read the HTTP probe paths and line numbers from GitLab CI for this merge request."""
        sha = head(mr)
        probes = []
        for number, row in lines(CI, sha):
            match = re.search(r'https?://(?:127\.0\.0\.1|localhost):\d+(/[\w/.-]*)', row)
            if match:
                probes.append({"path": match[1], "line": number})
        return {"sha": sha, "file": CI, "probes": probes}

    @server.tool(annotations=READ)
    def get_pipeline(mr: str) -> dict:
        """Read the actual pipeline status for the current merge request commit."""
        sha = head(mr)
        items = read("/pipelines", sha=sha, per_page=1)
        return {"sha": sha, "id": items[0]["id"] if items else None,
                "status": items[0]["status"] if items else "not_created"}

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True))
    def post_review(mr: str, sha: str, body: str) -> dict:
        """Publish one review per commit on an open, same-project merge request."""
        if head(mr) != sha or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("The reviewed commit is no longer current")
        if not body.startswith("**Ревью Bike API") or len(body) > 1800 or re.search(r"@|^/|<|!\[", body, re.M):
            raise ValueError("Unexpected review content")
        marker = f"<!-- chainwise-review:{sha} -->"
        path = f"/merge_requests/{mr}/notes"
        author = read("https://gitlab.lab10/api/v4/user")["id"]
        page = 1
        while True:
            notes = read(path, per_page=100, page=page)
            for note in notes:
                if note["author"]["id"] == author and marker in note["body"]:
                    return {"note": note["id"], "published": False, "sha": sha}
            if len(notes) < 100:
                break
            page += 1
        response = gitlab.post(path, json={"body": body + "\n\n" + marker})
        response.raise_for_status()
        return {"note": response.json()["id"], "published": True, "sha": sha}
else:
    raise SystemExit("Unknown MCP server role")

server.run(transport="streamable-http")
