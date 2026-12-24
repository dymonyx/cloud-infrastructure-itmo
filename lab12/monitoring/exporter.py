"""Read the execution history of the review workflow without modifying n8n."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3

QUERY = """
SELECT e.status, (julianday(e."stoppedAt") - julianday(e."startedAt")) * 86400, d.data
FROM execution_entity e LEFT JOIN execution_data d ON e.id=d."executionId"
WHERE e."workflowId"='ChainwiseReview12' AND e.status IN ('success','error','crashed','canceled')
ORDER BY e."stoppedAt", e.id
"""


def result(raw):
    # n8n stores objects as references into a flat array (flatted).
    table = json.loads(raw)
    def read(*keys):
        obj = table[0]
        for key in keys:
            item = obj[key]
            obj = table[int(item)] if isinstance(item, str) else item
        return obj
    root = ("resultData", "runData")
    if "Комментарий в GitLab" not in read(*root):
        return None
    output = (0, "data", "main", 0, 0, "json")
    if not read(*root, "Комментарий в GitLab", *output, "published"):
        return None
    return read(*root, "Сверить результат", *output, "verdict")


def metrics() -> bytes:
    with closing(sqlite3.connect("file:/data/database.sqlite?mode=ro", uri=True, timeout=2)) as db:
        rows = db.execute(QUERY).fetchall()
    reviews = [(result(raw), duration) for status, duration, raw in rows if status == "success" and raw]
    reviews = [(v,t) for v,t in reviews if v is not None]
    lines = []
    for metric, count in (("reviews",len(reviews)), ("findings",sum(v=="mismatch" for v,_ in reviews)),
                          ("errors",sum(s!="success" for s,_,_ in rows))):
        lines += [f"# TYPE chainwise_mr_{metric}_total counter", f"chainwise_mr_{metric}_total {count}"]
    if reviews:
        lines += ["# TYPE chainwise_mr_duration_seconds gauge",
                  f"chainwise_mr_duration_seconds {reviews[-1][1]:.6f}"]
    return ("\n".join(lines)+"\n").encode()


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return
        try:
            content = metrics()
        except (sqlite3.Error, ValueError, KeyError, IndexError, TypeError):
            self.send_error(503, "Execution history unavailable")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9100), MetricsHandler).serve_forever()
