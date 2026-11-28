"""A small local web page for trying the coder: upload a batch file or paste a note.

Start with:  python3 run.py --ui      (then open http://127.0.0.1:8765)

Standard library only. Listens on 127.0.0.1, so nothing is reachable from other machines.
"""
from __future__ import annotations

import csv
import io
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .batch import SUMMARY_FIELDS, Case, check, parse_cases, summary_rows
from .pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
PAGE = Path(__file__).with_name("web_page.html")
EXAMPLES = {"cases.jsonl", "cases.csv", "cases.txt"}
MAX_BYTES = 5 * 1024 * 1024
MAX_CASES = 500


class App:
    def __init__(self):
        self._pipes: dict[bool, Pipeline] = {}

    def pipe(self, online: bool) -> Pipeline:
        if online not in self._pipes:
            self._pipes[online] = Pipeline(online=online)
        return self._pipes[online]

    def run(self, cases: list[Case], online: bool) -> dict:
        pipe = self.pipe(online)
        out, rows = [], []
        for c in cases:
            res = pipe.run(c.note, c.id)
            rows += summary_rows(res)
            has_expect = bool(c.expected) or c.codes is not None
            problems = check(c, res) if has_expect else []
            out.append({"id": c.id, "note": c.note, "result": res,
                        "status": ("pass" if not problems else "fail") if has_expect else "unchecked",
                        "problems": problems})
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=SUMMARY_FIELDS)
        w.writeheader()
        w.writerows(rows)
        checked = [o for o in out if o["status"] != "unchecked"]
        return {"cases": out, "summary_csv": buf.getvalue(),
                "totals": {"cases": len(out), "checked": len(checked),
                           "passed": sum(o["status"] == "pass" for o in checked),
                           "failed": sum(o["status"] == "fail" for o in checked)}}


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):          # keep the terminal quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path).path            # ignore '?example=...'
            if path in ("/", "/index.html"):
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if path.startswith("/examples/"):
                name = path.rsplit("/", 1)[-1]
                if name in EXAMPLES:
                    ctype = "text/csv" if name.endswith(".csv") else "text/plain"
                    return self._send(200, (ROOT / "data" / "examples" / name).read_bytes(),
                                      f"{ctype}; charset=utf-8",
                                      {"Content-Disposition": f'attachment; filename="{name}"'})
            self._json(404, {"error": "not found"})

        def do_POST(self):
            if urlsplit(self.path).path != "/api/run":
                return self._json(404, {"error": "not found"})
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BYTES:
                return self._json(413, {"error": "file is larger than 5 MB"})
            try:
                req = json.loads(self.rfile.read(length) or b"{}")
                if req.get("note"):
                    cases = [Case("pasted_note", str(req["note"]).strip())]
                else:
                    name = str(req.get("filename") or "upload.txt")
                    suffix = "." + name.rsplit(".", 1)[-1] if "." in name else ".txt"
                    cases = parse_cases(str(req.get("content") or ""), suffix, name.rsplit(".", 1)[0])
                if not cases:
                    raise ValueError("no notes found")
                if len(cases) > MAX_CASES:
                    raise ValueError(f"at most {MAX_CASES} notes per file")
            except (ValueError, json.JSONDecodeError, KeyError) as exc:
                return self._json(400, {"error": f"Could not read the input: {exc}"})
            try:
                self._json(200, app.run(cases, online=not req.get("offline")))
            except Exception as exc:                 # report instead of dropping the connection
                self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

    return Handler


def serve(port: int = 8765, open_browser: bool = True) -> int:
    app = App()
    server = HTTPServer(("127.0.0.1", port), make_handler(app))
    url = f"http://127.0.0.1:{port}"
    print(f"Symptom coder UI running at {url}  (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
    return 0
