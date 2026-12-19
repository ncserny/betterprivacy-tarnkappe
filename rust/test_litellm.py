"""Integration test with a real LiteLLM proxy and a local recording upstream."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import request, error

seen = []
master = 'sk-' + secrets.token_hex(32)


class Upstream(BaseHTTPRequestHandler):
    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers['content-length']))))
        body = json.dumps(dict(id='chatcmpl-demo', model='gpt-4o-mini', created=1,
            object='chat.completion', choices=[dict(index=0, finish_reason='stop',
            message=dict(role='assistant', content='ok'))])).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def ready(proc, url):
    for _ in range(600):
        if proc.poll() is not None:
            raise RuntimeError(f'{url} failed to start')
        try:
            with request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return
        except (OSError, error.URLError):
            time.sleep(.1)
    raise TimeoutError(url)


def chat(*texts):
    body = dict(model='demo', messages=[dict(role='user', content=t) for t in texts])
    req = request.Request('http://127.0.0.1:18401/v1/chat/completions',
                          data=json.dumps(body).encode(), headers={'Authorization':'Bearer '+master,'Content-Type':'application/json'})
    try:
        with request.urlopen(req, timeout=25) as r:
            return r.status
    except error.HTTPError as e:
        return e.code


with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as mock:
    threading.Thread(target=mock.serve_forever, daemon=True).start()
    config = Path(tmp) / 'config.yaml'
    config.write_text(f"""general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
model_list:
  - model_name: demo
    litellm_params:
      model: openai/gpt-4o-mini
      api_base: http://127.0.0.1:{mock.server_port}/v1
      api_key: local-test-only
guardrails:
  - guardrail_name: betterprivacy
    litellm_params:
      guardrail: generic_guardrail_api
      mode: pre_call
      default_on: true
      api_base: http://127.0.0.1:18402
      api_key: os.environ/TARNKAPPE_API_KEY
      fail_on_error: true
      unreachable_fallback: fail_closed
""")
    env = dict(os.environ, LITELLM_MASTER_KEY=master, TARNKAPPE_API_KEY=secrets.token_hex(32),
               LITELLM_LOCAL_MODEL_COST_MAP='True', LITELLM_TELEMETRY='False',
               ORT_DYLIB_PATH=str(Path('target/model/libonnxruntime.so').resolve()))
    detector = subprocess.Popen(['target/release/tarnkappe', 'serve'],
                                env=dict(env, PORT='18402', BIND='127.0.0.1'))
    gateway = None
    try:
        ready(detector, 'http://127.0.0.1:18402/healthz')
        gateway = subprocess.Popen(['litellm', '--config', str(config), '--host', '127.0.0.1',
                                    '--port', '18401'], env=env)
        ready(gateway, 'http://127.0.0.1:18401/health/liveliness')
        status = chat('hello', 'Email demo@example.org')
        assert status == 200 and len(seen)==1, (status, seen)
        assert [m['content'] for m in seen[0]['messages']] == ['hello', 'Email [EMAIL]'], seen
        assert 'demo@example.org' not in json.dumps(seen)
        assert chat('{"name":"demo@example.org"}') >= 400 and len(seen)==1
        detector.terminate()
        detector.wait(timeout=10)
        assert chat('demo@example.org') >= 400 and len(seen)==1
        print('PASS: rewritten upstream, structured input blocked, unavailable guardrail fails closed')
    finally:
        for proc in (gateway, detector):
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        mock.shutdown()
