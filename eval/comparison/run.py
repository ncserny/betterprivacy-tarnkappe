"""One detector per process. Run on Linux with synthetic samples only."""
import argparse
import json
import os
import resource
import statistics
import subprocess
import time
from samples import samples, LANGS

parser = argparse.ArgumentParser()
parser.add_argument("engine", choices=["current", "candidate", "presidio", "gliner"])
parser.add_argument("--lang", choices=LANGS, help="Run one language in a fresh process for separate peak RSS")
parser.add_argument("--binary")
parser.add_argument("--model")
args = parser.parse_args()
labels = {"person": "PERSON", "location": "LOCATION", "organization": "ORG", "email": "EMAIL"}
proc = None
if args.engine in ("current", "candidate"):
    if not args.binary or not args.model:
        parser.error("Provide --binary and --model")
    proc = subprocess.Popen([args.binary, "mcp"], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            env={**os.environ, "TARNKAPPE_MODEL": args.model,
                                 "ORT_DYLIB_PATH": os.path.join(args.model, "libonnxruntime.so")})

    def rpc(method, params):
        print(json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)), file=proc.stdin, flush=True)
        return json.loads(proc.stdout.readline())["result"]

    rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "bench", "version": "1"}})
    print('{"jsonrpc":"2.0","method":"notifications/initialized"}', file=proc.stdin, flush=True)

    def predict(text, lang):
        result = rpc("tools/call", {"name": "detect_pii", "arguments": {"text": text}})
        return {(e["type"], e["start"], e["end"]) for e in json.loads(result["content"][0]["text"])["entities"]}
elif args.engine == "presidio":
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import SpacyNlpEngine, NerModelConfiguration
    models = [{"lang_code": lang, "model_name": lang + ("_core_web_sm" if lang == "en" else "_core_news_sm")} for lang in LANGS]
    mapping = {"PER":"PERSON","PERSON":"PERSON","GPE":"LOCATION","LOC":"LOCATION","ORG":"ORGANIZATION"}
    nlp = SpacyNlpEngine(models=models, ner_model_configuration=NerModelConfiguration(model_to_presidio_entity_mapping=mapping))
    engine = AnalyzerEngine(nlp_engine=nlp, supported_languages=list(LANGS))
    names = {"EMAIL_ADDRESS":"EMAIL","ORGANIZATION":"ORG","PERSON":"PERSON","LOCATION":"LOCATION"}

    def predict(text, lang):
        return {(names[e.entity_type], e.start, e.end) for e in engine.analyze(text=text, language=lang, entities=list(names)) if e.entity_type in names}
else:
    from gliner import GLiNER
    engine = GLiNER.from_pretrained(args.model or "urchade/gliner_multi_pii-v1", revision="1fcf13e85f4eef5394e1fcd406cf2ca9ea82351d")
    engine.eval()

    def predict(text, lang):
        return {(labels[e["label"]], e["start"], e["end"]) for e in engine.predict_entities(text, list(labels), threshold=0.5)}

for lang in ([args.lang] if args.lang else LANGS):
    times, detected, tp, total, demo = [], 0, 0, 0, []
    predict("Warm up", lang)
    for i, (text, gold) in enumerate(samples(lang)):
        start = time.perf_counter()
        found = predict(text, lang)
        times.append((time.perf_counter() - start) * 1000)
        if i < 3:
            demo.append([text,sorted(found)])
        found = {item for item in found if item[0] in labels.values()}
        tp += len(found & gold)
        detected += len(found)
        total += len(gold)
    print(json.dumps(dict(engine=args.engine, lang=lang, tp=tp, predicted=detected, gold=total,
                          precision=round(tp/max(1,detected),3), recall=round(tp/total,3),
                          f1=round(2*tp/(detected+total),3), median_ms=round(statistics.median(times),2),
                          demo=demo)), flush=True)
if proc:
    proc.stdin.close()
    if proc.wait(timeout=10):
        raise SystemExit(1)
rss = resource.getrusage(resource.RUSAGE_CHILDREN if proc else resource.RUSAGE_SELF).ru_maxrss
print(json.dumps({"peak_mib":round(rss/1024,1)}))
