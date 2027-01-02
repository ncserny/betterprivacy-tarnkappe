"""Small public fixture comparison. Run with PYTHONPATH=.. and Python dependencies."""
import json
import os
from pathlib import Path
import subprocess
from tarnkappe import Detector

fixtures = [
    'Laura Becker works at Nordwind GmbH in Hamburg.',
    'Bitte rufen Sie Anna Müller in Berlin an.',
    'Marie Dupont travaille à Lyon.',
    'José García vive en Madrid.',
    'Kontakt: demo@example.org',
    'IBAN DE89 3704 0044 0532 0130 00',
    'IBAN GB82 WEST 1234 5698 7654 32',
    'Visa 4111 1111 1111 1111',
    'IP: 192.0.2.42',
    'Standard : 01.42.68.53.00',
    'Llámame al 612 345 678 cuando puedas.',
    'Code postal : 69003',
    'PLZ: 10115',
    'Código postal: 08001',
    'C.P. 28014',
    'Je travaille chez la société Nordvent SAS depuis 2019.',
    'Lumière Éditions SARL',
    'Identifiant : 12345678Z',
    'Identifiant : X1234567L',
    'Identifiant : 1 84 12 76 451 089 46',
    'Identifiant : 85.07.30-033.28',
    'Identifiant : 756.1234.5678.97',
    'Numéro de registre national : 85073003328',
    'Commande 85073003328 expédiée',
    'Identifiant : 12345678A',
    'Identifiant : 756.1234.5678.98',
    'Identifiant : 85.07.30-033.29',
    'Rentenversicherungsnummer: 15 070649 C 103',
    'SVNR: 1237010180',
    'Bestellung 1237010180 wurde versandt',
    'Steuer-ID: 65929970489',
    'Steuer-IdNr. 65929970489',
    'Patienten-ID: 88123',
    'Herr Steuer hat die Steuer-ID 65929970489.',
    'USt-IdNr. DE136695976',
    'UID ATU13585627',
    'Fahrgestellnummer WVWZZZ1JZ3W386752',
    'Login from 2001:db8::8a2e:370:7334',
    'MAC 00:1A:2B:3C:4D:5E',
    'Max Mustermann, geb. 12.03.1985 in Köln',
    'Date of birth: March 12, 1985',
    'Fecha de nacimiento: 12 de marzo de 1985',
    'Das Meeting ist am 12.03.2025.',
    'Mein Ausweis L01X00T471 ist abgelaufen',
    'passport number 533401372',
    'Der Wagen B-MW 507 parkt im Hof',
    'plaque AB-123-CD',
    'DIN-EN 1090 gilt weiterhin',
    'Kundennummer: 4711-2234',
    'customer number is A-99812',
    'Ihre Kundennummer finden Sie oben rechts',
    'Passwort: Sommer2024!',
    'PIN: 4821',
    'Passwort vergessen?',
    'api_key=sk-abc123def456ghi789jkl012',
    'Benutzername: mmuster85',
    'TVA : FR 40 303 265 045',
    'IDE : CHE-116.281.710',
    'Steuernummer: 21/815/08150',
    'TVA : voir ci-dessous',
]
os.environ['ORT_DYLIB_PATH'] = str(Path('target/model/libonnxruntime.so').resolve())
detector = Detector()
messages = [dict(jsonrpc='2.0', id=i, method='tools/call',
                 params=dict(name='detect_pii', arguments=dict(text=t))) for i,t in enumerate(fixtures)]
payload = ''.join(json.dumps(m)+'\n' for m in messages)
lines = subprocess.check_output(['target/release/tarnkappe','mcp'], input=payload, text=True).splitlines()
different = 0
for t,line in zip(fixtures,lines,strict=True):
    ref = detector.detect(t, split_names=False)
    got = json.loads(json.loads(line)['result']['content'][0]['text'])['entities']
    def spans(items):
        return [(e['type'].replace('ORGANIZATION','ORG'), e['start'], e['end']) for e in items]
    if spans(ref) != spans(got):
        print(t, spans(ref), spans(got))
        different += 1
print(f'{len(fixtures)-different}/{len(fixtures)} full sets of spans agree')
if different: raise SystemExit(1)
