"""Disposable localhost n8n smoke test. Never use real credentials or ticket bodies."""
import copy
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

N8N = 'http://127.0.0.1:5678'
WORKFLOW = Path(__file__).parent / 'templates/support-intake.json'
TICKET_ID = '476f97f8-8566-4b6f-9f62-3a4da4200e11'
BODY = 'I was billed twice. Please contact demo@example.org about a refund.'
MASKED = BODY.replace('demo@example.org', '[EMAIL]')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    state = {'redaction': 'valid', 'model': 'billing', 'requests': []}

    class Mock(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            try:
                request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                state['requests'].append((self.path, request))
                if self.path == '/redact':
                    mode = state['redaction']
                    require(request == {'text': BODY}, 'Unexpected redactor request')
                    code, response = {
                        'valid': (200, {'text': MASKED, 'count': 1}),
                        'malformed': (200, {'text': BODY, 'count': True}),
                        'zero': (200, {'text': BODY, 'count': 0}),
                        'unchanged': (200, {'text': BODY, 'count': 1}),
                        'error': (503, {'error': BODY}),
                    }[mode]
                elif self.path == '/classify':
                    require(request['messages'][1] == {'role': 'user', 'content': MASKED}, 'Raw or unexpected model input')
                    require(TICKET_ID not in json.dumps(request) and 'demo@example.org' not in json.dumps(request), 'Identifier reached model')
                    mode = state['model']
                    code = 503 if mode == 'error' else 200
                    category, certainty = ('billing', 'uncertain') if mode == 'uncertain' else (mode, 'clear')
                    response = {'error': BODY} if mode == 'error' else {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({'queue': category, 'certainty': certainty})}}]}
                else:
                    code, response = 404, {}
            except Exception as exc:
                state['failure'] = str(exc)
                code, response = 400, {}
            payload = json.dumps(response).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    mock = ThreadingHTTPServer(('127.0.0.1', 0), Mock)
    thread = threading.Thread(target=mock.serve_forever, daemon=True)
    thread.start()
    endpoint = 'http://127.0.0.1:' + str(mock.server_port)
    c = httpx.Client(base_url=N8N + '/rest/', trust_env=False, timeout=60, headers={'browser-id': 'support-intake-ci', 'origin': N8N})
    try:
        for _ in range(180):
            try:
                if c.get(N8N + '/healthz/readiness').is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Disposable n8n not ready')

        def post(path, **body):
            return c.post(path, json=body).raise_for_status().json()['data']

        settings = c.get('settings').raise_for_status().json()['data']
        require(settings['userManagement']['showSetupOnFirstLoad'], 'Expected fresh disposable n8n')
        post('owner/setup', email='test@example.org', firstName='Support', lastName='Lab', password=secrets.token_urlsafe(24)+'aA3')
        access_key = secrets.token_urlsafe(24)
        credential = {}
        for kind, name, data in [('httpBearerAuth', 'Synthetic redactor', {'token':'test-redactor'}), ('httpBearerAuth','Synthetic model',{'token':'test-model'}), ('httpHeaderAuth','Synthetic intake',{'name':'X-Intake-Key','value':access_key})]:
            saved = post('credentials', name=name, type=kind, data=data)
            credential[name] = {kind:{key:saved[key] for key in ('id','name')}}
        w = json.loads(WORKFLOW.read_text())
        w.pop('active')
        names = {node['name']:node for node in w['nodes']}
        require(names['Redact only ticket body']['parameters']['url'] == 'https://api.betterprivacy.me/v1/pii/redact', 'Unexpected redactor destination')
        require(names['Classify masked ticket']['parameters']['url'] == 'https://api.openai.com/v1/chat/completions', 'Unexpected model destination')
        names['Redact only ticket body']['parameters']['url'] = endpoint+'/redact'
        names['Classify masked ticket']['parameters']['url'] = endpoint+'/classify'
        names['Redact only ticket body']['credentials'] = credential['Synthetic redactor']
        names['Classify masked ticket']['credentials'] = credential['Synthetic model']
        names['Authenticated support intake']['credentials'] = credential['Synthetic intake']
        # Import using the same API as the UI; published activation only in this isolated lab.
        workflow = post('workflows', **w)
        require(workflow['name'] == w['name'], 'Import failed')
        post('workflows/'+workflow['id']+'/activate', versionId=workflow['versionId'])
        url = N8N+'/webhook/betterprivacy-support-intake'
        # The publication outbox registers the webhook asynchronously. Wait for the registered route.
        for _ in range(45):
            anonymous = httpx.post(url, json={'ticket_id':TICKET_ID,'text':BODY}, trust_env=False, timeout=20)
            if anonymous.status_code != 404:
                break
            time.sleep(1)
        require(anonymous.status_code in (401,403), f'Webhook authentication check returned HTTP {anonymous.status_code}')
        require(not state['requests'], 'Unauthenticated request reached a provider')
        cases = [
            ('valid','billing','billing','category_suggested',2,{'text':BODY,'ticket_id':TICKET_ID}),
            ('valid','uncertain','review','classification_uncertain',2,{'text':BODY,'ticket_id':TICKET_ID}),
            ('valid','unexpected','review','classification_invalid',2,{'text':BODY,'ticket_id':TICKET_ID}),
            ('valid','error','review','classification_unavailable',2,{'text':BODY,'ticket_id':TICKET_ID}),
            ('malformed','billing','review','redaction_unverified',1,{'text':BODY,'ticket_id':TICKET_ID}),
            ('zero','billing','review','redaction_unverified',1,{'text':BODY,'ticket_id':TICKET_ID}),
            ('unchanged','billing','review','redaction_unverified',1,{'text':BODY,'ticket_id':TICKET_ID}),
            ('error','billing','review','redaction_unverified',1,{'text':BODY,'ticket_id':TICKET_ID}),
            ('valid','billing','review','invalid_input',0,{'text':'','ticket_id':TICKET_ID}),
        ]
        for redaction, model, queue, reason, calls, body in cases:
            state.update(redaction=redaction, model=model, requests=[])
            response = httpx.post(url, headers={'X-Intake-Key':access_key}, json={**body,'extra':'secret@example.org'}, trust_env=False, timeout=45)
            response.raise_for_status()
            actual = response.json()
            require(actual == {'ticket_id':TICKET_ID,'queue':queue,'reason':reason,'requires_human_review':queue=='review'}, f'Unexpected decision for {redaction}/{model}/{reason}: keys {list(actual)}')
            require(len(state['requests']) == calls and 'failure' not in state, 'Unexpected provider call or payload')
            print('PASS',redaction,model,reason,flush=True)
        require(not c.get('executions',params={'workflowId':workflow['id']}).raise_for_status().json()['data']['results'], 'Execution data retained')
        print('Fresh import, authenticated webhook, nine synthetic decisions and disabled execution storage verified.', flush=True)
    finally:
        c.close()
        mock.shutdown()
        mock.server_close()


if __name__ == '__main__':
    main()
