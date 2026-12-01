"""Export pretrained word vectors from spaCy's medium models into one compact file the runtime can use without spaCy.

Only the vector tables are exported. Their source is "Explosion fastText Vectors (OSCAR Common Crawl + Wikipedia)",
listed as CC0 in each package's meta.json; the packages themselves are MIT (en, de), LGPL-LR (fr) and GPL-3.0 (es)
because of the treebanks their parsers were trained on, none of which is used here.

    pip install spacy
    pip install --no-deps https://github.com/explosion/spacy-models/releases/download/en_core_web_md-3.8.0/en_core_web_md-3.8.0-py3-none-any.whl
    (likewise de_core_news_md, fr_core_news_md, es_core_news_md)
    python scripts/export_vectors.py --langs en de fr es --out tarnkappe/model/vectors.npz
"""
import argparse

import numpy as np
import spacy

MODELS = {"en": "en_core_web_md", "de": "de_core_news_md", "fr": "fr_core_news_md", "es": "es_core_news_md"}

ap = argparse.ArgumentParser()
ap.add_argument("--langs", nargs="+", default=["en", "de"])
ap.add_argument("--out", default="tarnkappe/model/vectors.npz")
a = ap.parse_args()
out = {"langs": np.frombuffer(",".join(a.langs).encode(), dtype=np.uint8)}
for lang in a.langs:
    nlp = spacy.load(MODELS[lang], exclude=["tagger", "parser", "ner", "lemmatizer", "attribute_ruler", "morphologizer",
                                            "senter", "tok2vec"])
    v = nlp.vocab.vectors
    words, rows = [], []
    for key, row in v.key2row.items():
        try:
            w = nlp.vocab.strings[key]
        except KeyError:
            continue
        if len(w) > 40 or any(c.isspace() for c in w):
            continue
        words.append(w); rows.append(row + 1)            # row 0 = unknown word
    # Drop "Paris" when "paris" has the same row: lookups fall back to lower case (features.Vectors.ids), so every
    # lookup gives the same row as before, with a fifth fewer keys to hold in memory.
    idx = dict(zip(words, rows))
    pairs = [(w, r) for w, r in zip(words, rows) if not (w != w.lower() and idx.get(w.lower()) == r)]
    words, rows = [w for w, _ in pairs], [r for _, r in pairs]
    table =np.vstack([np.zeros((1, v.data.shape[1]), dtype=np.float32), v.data])
    table /= np.maximum(np.linalg.norm(table, axis=1, keepdims=True), 1e-6)
    out[f"{lang}_words"] = np.frombuffer("\n".join(words).encode("utf-8"), dtype=np.uint8)
    out[f"{lang}_rows"] = np.array(rows, dtype=np.int32)
    out[f"{lang}_table"] = table.astype(np.float16)
    print(lang, "keys", len(words), "table", table.shape)
np.savez_compressed(a.out, **out)
