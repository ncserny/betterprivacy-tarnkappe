# Tarnkappe PII tagger v0.8 (model card)

A 2.6M-parameter token tagger for personal data in English, German, French and Spanish text
(France, French-speaking Switzerland, Belgium, Spain).
Labels: PERSON, ORG, LOCATION, STREET, ZIP, EMAIL, PHONE. The runtime (`tarnkappe/detect.py`)
adds regex detectors and splits PERSON into FIRST_NAME / LAST_NAME.

## Files and licences

| File | What | Licence |
| --- | --- | --- |
| `tagger.int8.onnx` | Quantised model used by default (5 MB) | CC BY-SA 4.0 (`LICENSE` in this folder) |
| `tagger.onnx` | Float32 model (10 MB) | CC BY-SA 4.0 |
| `vectors.npz` | Frozen input word vectors (52 MB), from spaCy's `en_core_web_md`, `de_core_news_md`, `fr_core_news_md` and `es_core_news_md` | CC0 vectors (see NOTICE for the packages' licences) |
| `first_names.txt` | First-name list for the name-splitting rule, sampled from Faker for the four languages and Belgium, plus common French and Spanish names | MIT |
| `thresholds.json` | Per-type decision thresholds, tuned for recall on development data by `scripts/tune_thresholds.py` (unchanged since v0.7) | Apache 2.0 |
| `profiles.json` | Named threshold sets; `pages` (person 0.3, organisation 0.4, company check 0.4) was chosen on hand-labelled web-page snippets | Apache 2.0 |
| `orgcheck.onnx` | Second check on company detections (gradient-boosted trees, 107 KB) | CC BY-SA 4.0 |
| `org_lexicon.json` | Word statistics for the company check, counted on the training corpora | CC BY-SA 4.0 |
| `institutions.txt` | v0.7: about 250 well-known organisations; v0.8 adds about 150 French and Spanish ones without a legal form (parties, media, public bodies, associations, platform companies), matched in the `pages` profile | Apache 2.0 |
| `metrics.json` | Test scores of the float32 model written by `train.py` | Apache 2.0 |

The weights are share-alike because the training data includes UNER English EWT and Wikipedia text (both CC BY-SA 4.0).
If you publish a modified version of the weights, it must carry the same licence and these credits.

## Training data

v0.8 is built by `scripts/build_four_languages.sh` from public data only: 135,000 examples from corpora and
teacher-labelled text, plus 58,000 generated ones.

| Data | Size | Licence |
| --- | --- | --- |
| [UNER English EWT](https://github.com/UniversalNER/UNER_English-EWT), train split | 12,543 sentences of web text | CC BY-SA 4.0 |
| [GermEval 2014](https://sites.google.com/site/germeval2014ner/), train split | 24,000 German Wikipedia/news sentences | CC BY 4.0 |
| [WNUT 2017](https://github.com/leondz/emerging_entities_17), train split | 3,395 social-media sentences | CC BY 4.0 |
| [Broad Twitter Corpus](https://github.com/GateNLP/broad_twitter_corpus), sections a, b, e, g | 6,192 tweets; its @handle labels are not used | CC BY 4.0 |
| [WikiNER](https://figshare.com/articles/dataset/Learning_multilingual_named_entity_recognition_from_Wikipedia/5462500) French and Spanish (silver labels) | 15,000 sentences per language | CC BY 4.0 |
| [MultiCoNER v2](https://registry.opendata.aws/multiconer/) French and Spanish (lower-case, fine types mapped) | 5,000 sentences per language | CC BY 4.0 |
| [Wikipedia](https://huggingface.co/datasets/wikimedia/wikipedia) (dump of 1 November 2023) in all four languages, labelled by [GLiNER2-PII](https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi), many wrapped in menu and footer lines, plus list-shaped examples built from their names | 24,000 page-like examples, plus 12,400 from paragraphs about companies | text CC BY-SA 4.0; teacher model Apache 2.0 |
| Page-like examples with company names and addresses from the [CompanyData.com](https://github.com/companydatacom/public-datasets) CC0 samples (eight cities, including Paris and Madrid) and stock-index constituents as listed on Wikipedia (S&P 500, STOXX 600, FTSE 100, DAX, MDAX, CAC 40, SMI, BEL 20, IBEX 35; names only) | 20,000 examples | CC0 1.0; names only |
| Sentences built by `scripts/brand_examples.py`: organisation names without a legal form in news, profile and list sentences, in all four languages | 24,000 examples | generated |
| Generated sentences (`tarnkappe/data.py`), including French, Swiss, Belgian and Spanish addresses, phones and legal notices | 50,000 | ours |
| [Presidio Research](https://github.com/microsoft/presidio-research) templates (even-numbered), rendered with our values | 8,000 | MIT |

Up to v0.7 the model was English/German only and also used 800 excerpts from 219 English Wikipedia company articles,
which are not part of v0.8.

No real personal data was collected for training. No non-commercial datasets were used.

## Evaluation

See [RESULTS.md](../../RESULTS.md) and the README section "French and Spanish". On 60 real French, Swiss, Belgian and
Spanish pages never used for training (888 items, labelled with AI assistance), v0.8 finds 96.8% of personal data
with 87.1% of its detections real (v0.7's tagger: 89.6% and 68.7%), and meets the release bar for every type. On the
English/German challenge set it meets the bar (98.4% found, 90.7% real). English organisations are slightly weaker
than in v0.7 (Presidio organisations 92.6% against 97.0%) and German news is 0.02 to 0.03 lower in strict F1. Persons
are found 96.4% of the time in English web text, 96.2% in German Wikipedia/news, 83.5% in tweets and 85.1% in mixed
social-media text. Strict person F1 on the WikiNER test is 0.86 (French) and 0.88 (Spanish). `thresholds.json` is
v0.7's.
