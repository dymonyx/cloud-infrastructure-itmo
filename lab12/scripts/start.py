"""Start the isolated lab, import the supplied workflow and register the GitLab webhook listener."""

from hashlib import file_digest
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://localhost:5678"
WORKFLOW_ID = "ChainwiseReview12"
MODEL = "qwen3:1.7b"
REGISTRY = "https://registry.ollama.ai/v2/library/qwen3"
MANIFEST_SHA = "8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7"
MODEL_DIR = "/root/.ollama/models"


def compose(*args, **kwargs):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, **kwargs)


def n8n(*args):
    compose("exec", "-T", "-u", "node", "n8n", "n8n", *args)


def open_local(path, data=None):
    if data is not None:
        request = Request(BASE_URL + path, data=json.dumps(data).encode(),
                          headers={"Content-Type": "application/json"})
    else:
        request = Request(BASE_URL + path)
    return urlopen(request, timeout=5)


def setup_owner():
    with open_local("/rest/settings") as response:
        settings = json.load(response)["data"]
    if not settings.get("userManagement", {}).get("showSetupOnFirstLoad"):
        return

    local = ROOT / "runtime"
    local.mkdir(mode=0o700, exist_ok=True)
    file = local / "n8n-owner.json"
    if file.exists():
        owner = json.loads(file.read_text())
    else:
        owner = {
            "email": "qa@chainwise.test", "firstName": "Chainwise", "lastName": "QA",
            "password": "Qa1!" + secrets.token_urlsafe(16),
        }
        with open(file, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as saved:
            json.dump(owner, saved, indent=2)
    with open_local("/rest/owner/setup", owner) as response:
        if response.status >= 300:
            raise RuntimeError("The local n8n owner setup failed")


def start_gitlab():
    lab = ROOT.parent / "lab10"
    compose_file = lab / "docker-compose.yml"
    if compose_file.is_file() and (lab / ".env").is_file():
        subprocess.run(["docker", "compose", "-f", str(compose_file), "up", "-d",
                        "gitlab", "keycloak", "nginx"], cwd=lab, check=True)


def wait_for_gitlab():
    # Test the same network, CA and read-only token as the MCP containers.
    probe = """
import ssl
from pathlib import Path
import httpx
url = "https://gitlab.lab10/api/v4/projects/root%2Fchainwise-bike-api/pipelines"
headers = {"PRIVATE-TOKEN": Path("/run/chainwise-gitlab/token").read_text().strip()}
ca = ssl.create_default_context(cafile="/run/chainwise-gitlab/ca.crt")
try:
    print(httpx.get(url, headers=headers, verify=ca, timeout=6).status_code)
except httpx.HTTPError:
    print("unavailable")
"""
    deadline = monotonic() + 200
    while monotonic() < deadline:
        status = compose("exec", "-T", "mcp-releases", "python", "-c", probe,
                         capture_output=True, text=True).stdout.strip()
        if status == "200":
            return
        if status in ("401", "403", "404"):
            raise SystemExit(f"GitLab вернул {status}. Проверь проект и токен read_api в runtime.")
        sleep(4)
    raise SystemExit("GitLab недоступен. Проверь сеть и сертификат из лабы 10.")


def setup_webhook_auth():
    secret = (ROOT / "runtime" / "webhook-secret").read_text().strip()
    if len(secret) < 24:
        raise SystemExit("Нужен секрет GitLab webhook длиной от 24 символов")
    data = [{"id": "ChainwiseGitLabHook", "name": "GitLab MR webhook",
             "type": "httpHeaderAuth", "data": {"name": "X-Gitlab-Token", "value": secret}}]
    compose("exec", "-T", "-u", "node", "n8n", "sh", "-ec",
            """umask 077; f=$(mktemp); trap 'rm -f "$f"' EXIT; cat > "$f"; n8n import:credentials --input="$f"
""",
            input=json.dumps(data), text=True)


def wait_for_n8n():
    deadline = monotonic() + 90
    while monotonic() < deadline:
        try:
            with open_local("/healthz/readiness") as response:
                if response.status == 200:
                    return
        except (URLError, OSError):
            pass
        sleep(2)
    raise RuntimeError("n8n did not start")


def download(url, target):
    subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                    "--retry", "2", "--max-time", "480", url, "-o", str(target)], check=True)


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def install_model(cache):
    # Fetch the published artifacts over host HTTPS and keep the standard Ollama layout.
    manifest = cache / "manifest.json"
    if not manifest.exists():
        download(f"{REGISTRY}/manifests/1.7b", manifest)
    if sha(manifest) != MANIFEST_SHA:
        raise RuntimeError("Unexpected Ollama manifest checksum")
    metadata = json.loads(manifest.read_text())
    manifest_dir = f"{MODEL_DIR}/manifests/registry.ollama.ai/library/qwen3"
    compose("exec", "-T", "ollama", "mkdir", "-p", f"{MODEL_DIR}/blobs", manifest_dir)
    for layer in [metadata["config"], *metadata["layers"]]:
        digest = layer["digest"]
        artifact = cache / digest.replace(":", "-", 1)
        if not artifact.exists():
            download(f"{REGISTRY}/blobs/{digest}", artifact)
        if artifact.stat().st_size != layer["size"] or sha(artifact) != digest.removeprefix("sha256:"):
            raise RuntimeError(f"Unexpected Ollama artifact checksum: {artifact.name}")
        compose("cp", str(artifact), f"ollama:{MODEL_DIR}/blobs/{artifact.name}")
    compose("cp", str(manifest), f"ollama:{manifest_dir}/1.7b")
    compose("exec", "-T", "ollama", "ollama", "show", MODEL, stdout=subprocess.DEVNULL)


def prepare_model():
    try:
        compose("exec", "-T", "ollama", "ollama", "show", MODEL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        print(f"Загружаю {MODEL} из официального реестра Ollama.", flush=True)
        with TemporaryDirectory(prefix="chainwise-qwen-") as work:
            install_model(Path(work))


if __name__ == "__main__":
    for required in ("gitlab-token", "gitlab-ca.crt", "review-token", "webhook-secret"):
        if not (ROOT / "runtime" / required).is_file():
            raise SystemExit(f"Нет runtime/{required}. Подключение GitLab описано в README.")
    start_gitlab()
    compose("build", "mcp-releases")
    compose("up", "-d", "--wait", "--wait-timeout", "130")
    prepare_model()
    wait_for_gitlab()
    setup_owner()
    setup_webhook_auth()
    n8n("import:workflow", "--input=/lab/workflow.json")
    n8n("publish:workflow", f"--id={WORKFLOW_ID}")
    compose("restart", "n8n")
    wait_for_n8n()
    print(f"История n8n: {BASE_URL}/workflow/{WORKFLOW_ID}/executions")
    print("Графики: http://localhost:3012/d/chainwise-review")
