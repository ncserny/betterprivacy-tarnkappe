#!/usr/bin/env bash
# Build the English / German / French / Spanish model from public data only, into data/model4/.
#
#   pip install -e ".[train,api]" gliner2 transformers pyarrow huggingface_hub spacy scikit-learn skl2onnx
#   bash scripts/fetch_data.sh                 # English/German corpora + WikiNER and MultiCoNER (fr, es)
#   bash scripts/build_four_languages.sh       # several hours on a laptop CPU; the teacher labelling is most of it
#
# Data and licences (see NOTICE):
#   Wikipedia paragraphs (CC BY-SA), one parquet file per language from huggingface.co/datasets/wikimedia/wikipedia,
#   labelled by fastino/gliner2-privacy-filter-PII-multi (Apache 2.0); WikiNER fr/es and MultiCoNER v2 fr/es (CC BY 4.0);
#   company names and addresses from CompanyData.com's public samples (CC0); word vectors from spaCy's medium models
#   (the vector tables are CC0, see scripts/export_vectors.py).
# The French and Spanish parts cover France, French-speaking Switzerland and Belgium, and Spain.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python}
OUT=data/model4
mkdir -p data/wiki data/companies "$OUT"

# 1. Wikipedia paragraphs, one file per language
$PY - <<'EOF'
from huggingface_hub import hf_hub_download
for path in ["20231101.de/train-00003-of-00020.parquet", "20231101.en/train-00005-of-00041.parquet",
             "20231101.fr/train-00004-of-00017.parquet", "20231101.es/train-00003-of-00013.parquet"]:
    hf_hub_download("wikimedia/wikipedia", path, repo_type="dataset", local_dir="data/wiki")
EOF
for l in de:00003-of-00020 en:00005-of-00041 fr:00004-of-00017 es:00003-of-00013; do
  lang=${l%%:*}
  [ -f data/wiki_$lang.txt ] || $PY scripts/wiki_snippets.py data/wiki/20231101.$lang/train-${l#*:}.parquet data/wiki_$lang.txt --n 5500
done

# 2. Teacher labels (about an hour per language on 2 CPU cores; the four run side by side)
for lang in de en fr es; do
  [ -f data/wiki_${lang}_gliner2.jsonl ] || OMP_NUM_THREADS=2 $PY scripts/distil_label.py data/wiki_$lang.txt \
    data/wiki_${lang}_gliner2.jsonl --teacher gliner2-plain --threshold 0.3 &
done
wait
# the last 1,000 paragraphs per language are kept away from the tagger: the company check is trained on them
for lang in de en fr es; do
  head -n 4500 data/wiki_${lang}_gliner2.jsonl > data/wiki_${lang}_train.jsonl
  tail -n 1000 data/wiki_${lang}_gliner2.jsonl > data/wiki2_${lang}.jsonl
done
cat data/wiki_de_train.jsonl data/wiki_en_train.jsonl > data/wiki_ende_train.jsonl

# 2b. More paragraphs about companies, from a second file per language (as v0.6 did for German and English)
$PY - <<'EOF'
from huggingface_hub import hf_hub_download
for path in ["20231101.de/train-00008-of-00020.parquet", "20231101.en/train-00015-of-00041.parquet",
             "20231101.fr/train-00010-of-00017.parquet", "20231101.es/train-00008-of-00013.parquet"]:
    hf_hub_download("wikimedia/wikipedia", path, repo_type="dataset", local_dir="data/wiki")
EOF
for spec in de:00008-of-00020:2400 en:00015-of-00041:2400 fr:00010-of-00017:2000 es:00008-of-00013:2000; do
  IFS=: read -r lang f n <<<"$spec"
  [ -f data/wikibiz_$lang.txt ] || $PY scripts/wiki_snippets.py data/wiki/20231101.$lang/train-$f.parquet data/wikibiz_$lang.txt --n $n --business 1.0
done
for lang in de en fr es; do
  [ -f data/wikibiz_${lang}_gliner2.jsonl ] || OMP_NUM_THREADS=2 $PY scripts/distil_label.py data/wikibiz_$lang.txt \
    data/wikibiz_${lang}_gliner2.jsonl --teacher gliner2-plain --threshold 0.3 &
done
wait
cat data/wikibiz_de_gliner2.jsonl data/wikibiz_en_gliner2.jsonl > data/wikibiz_ende.jsonl

# 3. Page-like examples
$PY scripts/build_distilled.py data/wiki_ende_train.jsonl data/distilled_ende.jsonl --lists 3000
$PY scripts/build_distilled.py data/wiki_fr_train.jsonl data/distilled_fr.jsonl --lists 1500 --lang fr
$PY scripts/build_distilled.py data/wiki_es_train.jsonl data/distilled_es.jsonl --lists 1500 --lang es
$PY scripts/build_distilled.py data/wikibiz_ende.jsonl data/distilledbiz_ende.jsonl --lists 2000
$PY scripts/build_distilled.py data/wikibiz_fr_gliner2.jsonl data/distilledbiz_fr.jsonl --lists 800 --lang fr
$PY scripts/build_distilled.py data/wikibiz_es_gliner2.jsonl data/distilledbiz_es.jsonl --lists 800 --lang es
for c in amsterdam berlin london los-angeles madrid new-york-city paris rome; do
  [ -f data/companies/$c.csv ] || curl -sSL -o data/companies/$c.csv \
    https://raw.githubusercontent.com/companydatacom/public-datasets/main/datasets/$c/$c-business-dataset-sample.csv
done
$PY - <<'EOF'
import csv
groups = {"ende": ["berlin", "london", "amsterdam", "rome", "los-angeles", "new-york-city"], "fr": ["paris"], "es": ["madrid"]}
for g, cities in groups.items():
    with open(f"data/companies/companies_{g}.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["company_name", "Street", "Postal code", "City"])
        for c in cities:                  # names and addresses only
            for r in csv.DictReader(open(f"data/companies/{c}.csv", encoding="utf-8-sig"), delimiter=";"):
                if (r.get("Company Name") or "").strip():
                    w.writerow([r["Company Name"].strip(), (r.get("Address 2") or r.get("Address 1") or "").strip(),
                                (r.get("Postal Code") or "").strip(), (r.get("City") or "").strip()])
EOF
# stock-index constituents as listed on Wikipedia (names only): S&P 500, STOXX 600, FTSE 100, DAX, MDAX, CAC 40, SMI,
# BEL 20, IBEX 35
mkdir -p data/indices
$PY - <<'EOF'
import csv, io, json, re, time, urllib.parse, urllib.request
import pandas as pd
UA = {"User-Agent": "tarnkappe-data-builder/0.1 (research script)"}
GROUPS = {"ende": ["List_of_S&P_500_companies", "STOXX_Europe_600", "FTSE_100_Index", "DAX", "MDAX"],
          "fr": ["CAC_40", "Swiss_Market_Index", "BEL_20"], "es": ["IBEX_35"]}
COL = re.compile(r"^(company|security|name|constituent)s?$", re.I)
clean = lambda n: re.sub(r"\s*\((?:Class|Series|share|shares)[^)]*\)\s*$", "", re.sub(r"\[.*?\]", "", n), flags=re.I).strip()
idx = {}
for page in sum(GROUPS.values(), []):
    html = urllib.request.urlopen(urllib.request.Request("https://en.wikipedia.org/api/rest_v1/page/html/" +
                                                         urllib.parse.quote(page), headers=UA), timeout=30).read().decode()
    names = []
    for t in pd.read_html(io.StringIO(html)):
        cols = [c for c in t.columns if COL.match(str(c if not isinstance(c, tuple) else c[-1]).strip())]
        if cols and len(t) >= 15:
            names += [clean(str(x)) for x in t[cols[0]].dropna()]
    idx[page] = sorted({n for n in names if 2 < len(n) < 60})
    time.sleep(2)
json.dump(idx, open("data/indices/index_constituents.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
open("data/indices/company_names.txt", "w", encoding="utf-8").write("\n".join(sorted({n for v in idx.values() for n in v})) + "\n")
for g, pages in GROUPS.items():
    rows = list(csv.reader(open(f"data/companies/companies_{g}.csv", encoding="utf-8")))
    seen = {r[0] for r in rows[1:]}
    rows += [[n, "", "", ""] for n in sorted({n for p in pages for n in idx[p]} - seen)]
    csv.writer(open(f"data/companies/companies_{g}_idx.csv", "w", encoding="utf-8", newline="")).writerows(rows)
EOF
$PY scripts/company_examples.py data/companies/companies_ende_idx.csv data/company_pages_ende.jsonl --split train --noise --n 10000
$PY scripts/company_examples.py data/companies/companies_fr_idx.csv data/company_pages_fr.jsonl --split train --noise --n 5000 --lang fr
$PY scripts/company_examples.py data/companies/companies_es_idx.csv data/company_pages_es.jsonl --split train --noise --n 5000 --lang es
$PY scripts/brand_examples.py data/companies/companies_ende_idx.csv data/brand_pages.jsonl --names data/indices/company_names.txt --n 12000
$PY scripts/brand_examples.py data/companies/companies_fr_idx.csv data/brand_pages_fr.jsonl --names data/indices/company_names.txt --n 6000 --lang fr
$PY scripts/brand_examples.py data/companies/companies_es_idx.csv data/brand_pages_es.jsonl --names data/indices/company_names.txt --n 6000 --lang es

# 4. Vectors, tagger, thresholds, company check
$PY scripts/export_vectors.py --langs en de fr es --out $OUT/vectors.npz
for f in profiles.json thresholds.json orgcheck.onnx org_lexicon.json LICENSE README.md; do cp -n tarnkappe/model/$f $OUT/ || true; done
$PY train.py --out $OUT --gold-repeat 2 --wikiner 10000 --vec-out 256 --extra data/distilled_ende.jsonl data/distilled_fr.jsonl data/distilled_es.jsonl \
  data/distilledbiz_ende.jsonl data/distilledbiz_fr.jsonl data/distilledbiz_es.jsonl \
  data/company_pages_ende.jsonl data/company_pages_fr.jsonl data/company_pages_es.jsonl \
  data/brand_pages.jsonl data/brand_pages_fr.jsonl data/brand_pages_es.jsonl
# The shipped thresholds are kept (see README, "French and Spanish"); tune_thresholds.py's choice is kept for reference.
$PY scripts/tune_thresholds.py $OUT && mv $OUT/thresholds.json $OUT/thresholds.tuned.json && cp tarnkappe/model/thresholds.json $OUT/
$PY scripts/build_org_lexicon.py --langs en de fr es --out $OUT/org_lexicon.json \
  --wiki data/wiki_ende_train.jsonl data/wiki_fr_train.jsonl data/wiki_es_train.jsonl \
  data/wikibiz_ende.jsonl data/wikibiz_fr_gliner2.jsonl data/wikibiz_es_gliner2.jsonl
$PY scripts/train_orgcheck.py data/wiki2_de.jsonl,data/wiki2_en.jsonl,data/wiki2_fr.jsonl,data/wiki2_es.jsonl \
  data/company_pages_ende.jsonl,data/company_pages_fr.jsonl,data/company_pages_es.jsonl $OUT
