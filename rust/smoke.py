"""Exercise the release binary with synthetic text only. Run after build.sh."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import json
import os
import secrets
import subprocess
import time
from urllib import request, error

binary = './target/release/tarnkappe'
os.environ['ORT_DYLIB_PATH'] = os.path.abspath('target/model/libonnxruntime.so')
key = secrets.token_hex(32)
port = os.getenv('TEST_PORT', '18181')
base = 'http://127.0.0.1:' + port

def call(path, body=None, status=200, token=key):
    req = request.Request(base + path, headers={'Content-Type':'application/json',
        'Authorization':'Bearer ' + token}, data=json.dumps(body).encode() if body is not None else None)
    try:
        with request.urlopen(req, timeout=5) as r:
            assert r.status == status
            return json.load(r)
    except error.HTTPError as e:
        assert e.code == status, e.code

with subprocess.Popen([binary, 'serve'], env=dict(os.environ, PORT=port, BIND='127.0.0.1', TARNKAPPE_API_KEY=key)) as p:
    try:
        for i in range(100):
            assert p.poll() is None
            try:
                assert call('/healthz') == {'status':'ok'}
                break
            except error.URLError:
                time.sleep(.1)
        else:
            raise TimeoutError('startup')
        call('/v1/detect', {'text':'abc'}, 401, 'bad')
        call('/v1/redact', {'text':'a'*16385}, 422)
        call('/v1/redact', {'text':'{"key":"value"}'}, 422)
        call('/v1/redact', {'text':'a'*66000}, 413)
        for text, expected in [
            ('Laura Becker works at Nordwind GmbH in Hamburg.', '[PERSON] works at [ORG] in [LOCATION].'),
            ('Bitte rufen Sie Anna Müller in Berlin an.', 'Bitte rufen Sie [PERSON] in [LOCATION].'),
            ('Marie Dupont travaille à Lyon.', '[PERSON] travaille à [LOCATION].'),
            ('José García vive en Madrid.', '[PERSON] vive en [LOCATION].')]:
            assert call('/v1/redact',{'text':text})['text']==expected, text
        s='📩 Émail demo@example.org'
        r=call('/v1/detect',{'text':s})
        assert any(s[e['start']:e['end']]=='demo@example.org' for e in r['entities']), r
        # Concurrent callers must queue instead of racing for the detector.
        start = Barrier(4, timeout=5)
        def burst(index):
            start.wait()
            payload = f'{index}: demo@example.org'
            return call('/v1/pii/redact', {'text': payload})['text']
        with ThreadPoolExecutor(4) as pool:
            assert list(pool.map(burst, range(4))) == [f'{i}: [EMAIL]' for i in range(4)]
        prefix='/v1/pii/'
        assert len(call('/openapi.json')['paths'])==5
        assert call(prefix+'redact',{'text':'demo@example.org'})['text']=='[EMAIL]'
        r=call(prefix+'pseudonymize',{'text':'📩 demo@example.org, demo@example.org'})
        assert r['text']=='📩 [EMAIL_1], [EMAIL_1]', r
        r=call(prefix+'batch',{'texts':['a@example.org','b@example.org','a@example.org'],'mode':'pseudonymize'})
        assert r=={'texts':['[EMAIL_1]','[EMAIL_2]','[EMAIL_1]'],'count':3}, r
        assert call(prefix+'pseudonymize',{'text':'b@example.org'})['text']=='[EMAIL_1]'
        r=call(prefix+'redact-json',{'data':{'invoice_id':42,'items':[{'email':'demo@example.org'},True,None,{'zip':'10625'}]}})
        assert r=={'data':{'invoice_id':42,'items':[{'email':'[EMAIL]'},True,None,{'zip':'[ZIP]'}]},'count':2},r
        call(prefix+'batch',{'texts':['x']*33},422)
        call(prefix+'batch',{'texts':['x'*9000]*2},422)
        call(prefix+'redact-json',{'data':['x']*129},422)
        call(prefix+'redact-json',{'data':[], 'mode':'unsafe'},422)
        call(prefix+'pseudonymize',{'text':'hi'},401,'bad')
        guard='/beta/litellm_basic_guardrail_api'
        assert call(guard,{'texts':['hello']})['action']=='NONE'
        assert call(guard,{'texts':['hello'],'images':['x']})['action']=='BLOCKED'
        assert call(guard,{'texts':['hello','demo@example.org']})=={'action':'GUARDRAIL_INTERVENED','texts':['hello','[EMAIL]']}
        print('HTTP, authentication, limits, multilingual spans and guardrail passed')
    finally:
        p.terminate()

messages=[{'jsonrpc':'2.0','id':i,'method':m,'params':arg} for i,(m,arg) in enumerate([
    ('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'test','version':'1'}}),
    ('tools/list',{}),('tools/call',{'name':'redact_pii','arguments':{'text':'demo@example.org'}})])]
messages.insert(1,{'jsonrpc':'2.0','method':'notifications/initialized'})
output=subprocess.check_output([binary,'mcp'],input=''.join(json.dumps(m)+'\n' for m in messages),text=True)
a,b,c=[json.loads(line)['result'] for line in output.splitlines()]
assert a['serverInfo']['name']=='tarnkappe' and len(b['tools'])==5
assert json.loads(c['content'][0]['text'])['text']=='[EMAIL]'
print('MCP initialize, discovery and redaction passed')
