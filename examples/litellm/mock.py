"""A synthetic fixture. Never echo user input or log request bodies."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Provider(BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers['Content-Length']))
        payload = json.loads(raw)
        self.server.calls += 1
        messages = [m.get('content') for m in payload.get('messages', [])]
        ok = messages == ['hello', 'Email [EMAIL]'] and b'demo@example.org' not in raw
        self.reply(dict(id='chatcmpl-demo', model='gpt-4o-mini', created=1,
                        object='chat.completion', choices=[dict(index=0, finish_reason='stop',
                        message=dict(role='assistant', content='PASS' if ok else 'FAIL'))]))

    def do_GET(self):
        self.reply({'calls': self.server.calls})

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('0.0.0.0', 8000), Provider) as server:
        server.calls = 0
        server.serve_forever()
