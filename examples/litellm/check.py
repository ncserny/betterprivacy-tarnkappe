"""Exercise a running demo with synthetic inputs. Use only against the demo proxy."""
import json
import os
import sys
import time
from urllib import error, request

base = 'http://127.0.0.1:4000'


def chat(*texts):
    body = dict(model='demo', messages=[dict(role='user', content=t) for t in texts])
    req = request.Request(base + '/v1/chat/completions', data=json.dumps(body).encode(),
                          headers={'Content-Type': 'application/json',
                                   'Authorization': 'Bearer ' + os.environ['LITELLM_MASTER_KEY']})
    try:
        with request.urlopen(req, timeout=60) as res:
            return res.status, json.load(res)
    except error.HTTPError as exc:
        return exc.code, None


for _ in range(90):
    try:
        with request.urlopen(base + '/health/liveliness', timeout=2) as res:
            if res.status == 200:
                break
    except (OSError, error.URLError):
        time.sleep(1)
else:
    raise SystemExit('Proxy did not become ready')

if sys.argv[1:] == ['--offline']:
    code, _ = chat('Email demo@example.org')
    if code < 400:
        raise SystemExit('Expected a rejection while detector is offline')
    print('PASS: offline guardrail rejected the request')
elif not sys.argv[1:]:
    code, data = chat('hello', 'Email demo@example.org')
    if code != 200 or data['choices'][0]['message']['content'] != 'PASS':
        raise SystemExit(f'Expected the exact redacted fixture at the provider (HTTP {code})')
    code, _ = chat('{"email":"demo@example.org"}')
    if code < 400:
        raise SystemExit('Expected serialized JSON to be rejected')
    print('PASS: redacted messages arrived in order and structured input was blocked')
else:
    raise SystemExit('Usage: python3 check.py [--offline]')
