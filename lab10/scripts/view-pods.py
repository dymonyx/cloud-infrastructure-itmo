#!/usr/bin/env python3
"""Show the current lab10-ci pods in a local, read-only browser view."""

from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess


KUBECONFIG = Path(__file__).resolve().parents[1] / "runtime/kind/host.kubeconfig"
NAMESPACE = "lab10-ci"

PAGE = """<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="2">
<title>Поды lab10-ci</title>
<style>
body { margin: 0; background: #f5f7fb; color: #172239; font: 16px/1.5 system-ui; }
main { max-width: 1050px; margin: 4rem auto; padding: 0 1.5rem; }
h1 { margin: 0 0 .5rem; }
p { margin: 0 0 1.5rem; color: #46546a; }
table { width: 100%; border-collapse: collapse; background: white; }
td, th { padding: .8rem 1rem; text-align: left; border-bottom: 1px solid #dce2eb; }
th { background: #e8edf5; }
td:first-child { overflow-wrap: anywhere; }
.running { color: #11713b; font-weight: 600; }
</style>
<main>
<h1>Поды lab10-ci</h1>
<p>Кластер kind-lab10 · Обновляется каждые 2 секунды</p>
CONTENT
</main>
</html>
"""


LINKS = (
    ("Вход через Keycloak", (
        ("Консоль Keycloak", "https://keycloak.lab10/admin/"),
        ("Вход в GitLab", "https://gitlab.lab10/users/sign_in"),
        ("Вход в Grafana", "https://grafana.lab10/login"),
    )),
    ("Проверки nginx", (
        ("Форма входа для Network", "https://gitlab.lab10/users/sign_in"),
        ("Запрет на вход в /admin", "https://gitlab.lab10/admin"),
    )),
    ("Пайплайн Bike API", (
        ("Настройки раннеров GitLab", "https://gitlab.lab10/root/chainwise-bike-api/-/settings/ci_cd"),
        ("Пайплайны GitLab", "https://gitlab.lab10/root/chainwise-bike-api/-/pipelines"),
        ("Поды lab10-ci", "/"),
        ("Container Registry", "https://gitlab.lab10/root/chainwise-bike-api/container_registry"),
    )),
    ("Мониторинг nginx", (
        ("Цели Prometheus", "http://127.0.0.1:9098/targets"),
        ("Дашборд Grafana", "https://grafana.lab10/d/chainwise-nginx/chainwise-nginx"),
        ("Алерты Prometheus", "http://127.0.0.1:9098/alerts"),
    )),
)


def links_page():
    sections = []
    for title, links in LINKS:
        items = "".join(
            f'<li><a href="{escape(url, quote=True)}" target="_blank" rel="noopener">{escape(label)}</a></li>'
            for label, url in links
        )
        sections.append(f"<h2>{escape(title)}</h2><ul>{items}</ul>")
    return (
        PAGE.replace('<meta http-equiv="refresh" content="2">', "")
        .replace("Поды lab10-ci", "Ссылки для скриншотов")
        .replace("<p>Кластер kind-lab10 · Обновляется каждые 2 секунды</p>", "")
        .replace("CONTENT", "".join(sections))
    )


def pods_table():
    response = subprocess.run(
        ["kubectl", "--kubeconfig", str(KUBECONFIG), "--request-timeout=4s",
         "-n", NAMESPACE, "get", "pods", "-o", "json"],
        check=True, capture_output=True, text=True, timeout=6,
    )
    pods = json.loads(response.stdout)["items"]
    if not pods:
        return "<p>В namespace lab10-ci нет подов.</p>"

    rows = []
    for pod in sorted(pods, key=lambda item: item["metadata"]["name"]):
        pod_status = pod["status"]
        phase = pod_status.get("phase", "Unknown")
        ready = sum(status["ready"] for status in pod_status.get("containerStatuses", []))
        total = len(pod["spec"]["containers"])
        css_class = "running" if phase == "Running" else ""
        rows.append(
            f'<tr><td>{escape(pod["metadata"]["name"])}</td>'
            f'<td class="{css_class}">{escape(phase)}</td><td>{ready}/{total}</td></tr>'
        )
    return (
        "<table><thead><tr><th>Под</th><th>Статус</th><th>Готовность</th></tr></thead><tbody>"
        + "".join(rows) + "</tbody></table>"
    )


class View(BaseHTTPRequestHandler):
    def do_GET(self):
        status = 200
        if self.path == "/links":
            page = links_page()
        elif self.path == "/":
            try:
                content = pods_table()
            except (OSError, subprocess.SubprocessError):
                content = "<p>Не удалось прочитать поды. Проверь запуск kind и наличие kubeconfig.</p>"
                status = 503
            page = PAGE.replace("CONTENT", content)
        else:
            self.send_error(404)
            return
        body = page.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 8008), View) as server:
        print("Список подов открыт на http://127.0.0.1:8008", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
