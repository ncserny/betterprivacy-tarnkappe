"""Measure full sensitive-value coverage on eval/challenge_v1.txt, including partial leaks."""
import collections
import json
import os
from pathlib import Path
import subprocess

from eval import challenge
from tarnkappe import Detector

cases = challenge.load()


def score(name, predictions):
    misses = collections.Counter()
    total = extra = 0
    for case, entities in zip(cases, predictions, strict=True):
        text = case['text']
        covered = {i for e in entities for i in range(e['start'], e['end']) if not text[i].isspace()}
        gold = set()
        for start, end, kind in case['spans']:
            total += 1
            required = {i for i in range(start, end) if not text[i].isspace()}
            gold.update(required)
            if required - covered:
                misses[kind] += 1
        extra += len(covered - gold)
    print(f'{name}: {total - misses.total()}/{total} fully masked, '
          f'{extra} extra non-space characters masked. Misses: {dict(misses)}')


if __name__ == '__main__':
    d = Detector()
    score('Python', (d.detect(c['text']) for c in cases))
    os.environ['ORT_DYLIB_PATH'] = str(Path('target/model/libonnxruntime.so').resolve())
    messages = [dict(id=i, jsonrpc='2.0', method='tools/call',
                     params=dict(name='detect_pii', arguments=dict(text=c['text'])))
                for i, c in enumerate(cases)]
    payload = ''.join(json.dumps(m)+'\n' for m in messages)
    lines = subprocess.check_output(['target/release/tarnkappe', 'mcp'], input=payload, text=True)
    score('Rust', (json.loads(json.loads(line)['result']['content'][0]['text'])['entities']
                   for line in lines.splitlines()))
