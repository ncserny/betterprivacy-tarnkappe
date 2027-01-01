"""Stands in for the hosted API's skill check, tracker check, breach list and usage routes,
which the local Tarnkappe server does not have. Answers are fixed; each echoes enough of the
request for check.py and check.mjs to see what the SDK sent. Run: python stub.py PORT"""
import base64
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlsplit

KEY = os.environ["TARNKAPPE_API_KEY"]
USAGE = {"plan": "free", "period": "2027-01", "active": True, "monthly_requests": 1000,
         "requests_per_minute": 10, "requests": 3, "bytes": 42}
SCAN = {"url": "https://example.com/", "final_url": "https://example.com/", "title": "Example",
        "checked_at": 1798802748, "level": "low", "score": 2, "tracker_count": 1,
        "trackers": [{"name": "Example Analytics", "company": "Example", "category": "analytics",
                      "source": "page", "evidence": "https://stats.example/a.js"}],
        "hosts": [{"host": "stats.example", "kinds": ["script"], "tracker": "Example Analytics"}],
        "cookies": [], "protections": {"referrer_policy": False, "content_security_policy": False,
                                       "strict_transport": True, "permissions_policy": False},
        "containers": [], "third_party_forms": []}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def admitted(self):
        if self.headers.get("Authorization") == "Bearer " + KEY:
            return True
        self.send_response(401)
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def do_GET(self):
        if not self.admitted():
            return
        url = urlsplit(self.path)
        if url.path == "/v1/usage":
            return self.answer(200, USAGE)
        if url.path == "/v1/breaches":
            sent = dict(parse_qsl(url.query))
            entry = {"id": "example-2027-01", "org": "Example Ltd", "country": "DE",
                     "sector": "retail", "disclosed_on": "2027-01-01", "day_unknown": False,
                     "people": None, "basis": "company", "data": ["emails", "passwords"],
                     "domain": "example.com", "occurred_on": "2026-12", "passwords": "weak",
                     "summary": json.dumps(sent, sort_keys=True, ensure_ascii=False),
                     "sources": [{"url": "https://example.com/notice", "site": "example.com"}],
                     "first_seen": "2027-01-01T00:00:00Z", "updated": "2027-01-01T00:00:00Z"}
            return self.answer(200, {"total": 1, "updated": entry["updated"], "breaches": [entry]})
        self.answer(404, {})

    def do_POST(self):
        if not self.admitted():
            return
        sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/skill-check":
            if list(sent) != ["input_base64"]:
                return self.answer(400, {})
            text = base64.b64decode(sent["input_base64"], validate=True).decode()
            if not text.strip():
                return self.answer(422, {"error": "Send a skill, a prompt, a link or a command to check."})
            finding = {"id": "pipe-to-shell", "severity": "critical", "category": "execution",
                       "title": "Downloads and runs a script", "detail": "Runs code from the network.",
                       "evidence": text, "file": "Pasted text", "line": 1, "count": 1, "source": "pattern"}
            return self.answer(200, {"kind": "text", "subject": "Pasted text", "score": 75,
                                     "level": "danger", "summary": "Runs a downloaded script.",
                                     "findings": [finding], "positives": [], "facts": [],
                                     "files": {"analyzed": 1, "total": 1, "names": ["Pasted text"]},
                                     "reviewed": False, "notes": [], "limits": []})
        if self.path == "/v1/tracker-check":
            if sent == {"url": "localhost"}:
                return self.answer(422, {"error": "That is not a public web address we can check.",
                                         "code": "invalid_url"})
            if sent == {"url": "busy.example"}:
                return self.answer(429, {"error": "Rate limit reached: 10 requests a minute.",
                                         "code": "rate_limited", "limit": 10, "retry_after": 7},
                                   [("Retry-After", "7")])
            if sent == {"url": "example.com"}:
                return self.answer(200, SCAN)
            return self.answer(400, {})
        self.answer(404, {})


HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
