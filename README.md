# betterprivacy-tarnkappe

[![Hugging Face model](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-ndrcsr%2Ftarnkappe-yellow)](https://huggingface.co/ndrcsr/tarnkappe)
[![Code: Apache 2.0](https://img.shields.io/badge/code-Apache%202.0-blue)](LICENSE)
[![Weights: CC BY-SA 4.0](https://img.shields.io/badge/weights-CC%20BY--SA%204.0-lightgrey)](https://creativecommons.org/licenses/by-sa/4.0/)

Find and mask personal data (PII) in German, English, French and Spanish text for GDPR (DSGVO / RGPD) work: fast, small, on a plain CPU.
Built for [BetterPrivacy](https://betterprivacy.me). The model is also on Hugging Face:
**[huggingface.co/ndrcsr/tarnkappe](https://huggingface.co/ndrcsr/tarnkappe)**.

| Before | After |
| --- | --- |
| Hallo, ich bin Laura Becker von der Nordwind GmbH in Hamburg. Erreichbar unter 0171 3920045 oder laura.becker@nordwind.de. | Hallo, ich bin [FIRST_NAME] [LAST_NAME] von der [ORGANIZATION] in [LOCATION]. Erreichbar unter [PHONE] oder [EMAIL]. |

*Tarnkappe* is the cloak of invisibility from German legend. This library finds the personal
data in a text so it can be flagged or hidden.

- **Fast:** about 1.5 ms per short text on one CPU core. No GPU.
- **Small:** 5 MB model plus 52 MB of word vectors for four languages; about 200 MB of memory. Three runtime dependencies (`numpy`, `onnxruntime`, `phonenumbers`).
- **Local processing:** the Python library and Rust binary can process text on your machine without a hosted API key.
- **Open:** code, weights, training script and benchmark are all in this repository.

> **Status: v0.8.4.** Same tagger as v0.8.2, with new pattern rules: birth dates, identity card and passport numbers, licence plates,
> customer numbers and credentials (passwords, API keys, tokens), after the German and Austrian identifiers, VAT numbers, vehicle
> identification numbers and IPv6 addresses of v0.8.3.
> v0.8 adds French and Spanish (v0.8.0) and cuts memory to 200 MB (v0.8.1). v0.8.2 retrains the tagger:
> English organisations and German are now better than in v0.7 (Presidio organisations 98.5%, German news F1 +0.05). Meets its [release bar](#release-bar) on 60 real French and Spanish
> pages and on the English/German challenge set; weaker on informal text. Read [Limits](#limits) before relying on it.

## Use Tarnkappe

| If you want to… | Start here |
| --- | --- |
| Call the hosted API from an app or agent | [BetterPrivacy for Developers](https://betterprivacy.me/developers) · [API keys](https://betterprivacy.me/developers/keys) · [API reference](https://api.betterprivacy.me/docs) |
| Check latency, usage and API errors | [Operations and benchmarks](ops/README.md) |
| Keep text on your machine | [Rust CLI, HTTP server and MCP over stdio](rust/README.md) |
| Inspect text before LiteLLM forwards it | [LiteLLM setup and Docker Compose test](examples/litellm/README.md) |
| Protect chat requests in Kong Gateway | [Kong plugin and test](integrations/kong/README.md) |
| Use the Python detector or train the model | [Python quick start](#quick-start) · [Training and evaluation](#train-and-evaluate) |

### Developer SDKs

Install the server SDKs from [PyPI](https://pypi.org/project/betterprivacy-sdk/) or [npm](https://www.npmjs.com/package/@betterprivacy/sdk). Both have a 0.3.0 release, which adds the hosted API's skill check, tracker check, breach list and usage.

```sh
python -m pip install betterprivacy-sdk
npm install @betterprivacy/sdk
```

- [OpenAI, Anthropic, LangChain and Vercel AI SDK examples](examples/providers/)
- [OpenAI Agents SDK input and output guardrails](integrations/openai-agents/)
- [Vercel AI SDK 6 middleware for generation and streaming](integrations/vercel/)
- [LangChain Python adapter for prompts and documents](integrations/langchain/)
- [LlamaIndex ingestion and redaction](integrations/llamaindex/)
- [n8n community node](integrations/n8n/)
- [n8n workflows for email, support tickets and Qdrant](integrations/n8n/templates/)
- [MCP Registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.ncserny%2Fbetterprivacy/versions/latest)
- [Four-language detector smoke test](eval/comparison/)


Use `protect` to restore exact placeholders locally once per response. Both clients support `detect`, `redact`, `pseudonymize`, `batch` and JSON masking
(`redact_json` in Python, `redactJson` in TypeScript). The default endpoint sends text to
BetterPrivacy. To keep text local, set the loopback origin and pass your local key explicitly.
Detection offsets count Unicode code points with an exclusive end. In JavaScript use
`Array.from(text).slice(start, end).join("")` for spans containing emoji.

### Hosted BetterPrivacy API

Create a project key and set `BETTERPRIVACY_API_KEY` in your server environment. This example sends synthetic text to BetterPrivacy.

```sh
curl -fsS https://api.betterprivacy.me/v1/pii/redact \
  -H "Authorization: Bearer $BETTERPRIVACY_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Contact demo@example.org"}'
```

For remote MCP, use `https://api.betterprivacy.me/mcp` with Streamable HTTP and the same bearer token. REST and MCP share a project quota. See the [developer docs](https://betterprivacy.me/developers/docs) and [OpenAPI schema](https://api.betterprivacy.me/openapi.json).

### Docker and LiteLLM

Run `bash examples/litellm/test.sh` from the repository root to verify redaction with a real LiteLLM proxy and a local mock provider. No external model key is needed. See the [Compose guide](examples/litellm/README.md) for requirements and the [standalone Docker instructions](rust/README.md#docker).

### Local Rust preview

From the repository root on Linux x86-64 with Rust 1.88+ and Python 3.12 with venv installed, build and run the CLI without an API key.

```sh
bash rust/build.sh
export TARNKAPPE_MODEL="$PWD/rust/target/model"
export ORT_DYLIB_PATH="$TARNKAPPE_MODEL/libonnxruntime.so"
printf '%s' 'Contact demo@example.org' | rust/target/release/tarnkappe redact
# {"count":1,"text":"Contact [EMAIL]"}
```

Run `rust/target/release/tarnkappe serve` in the same shell and open the [local playground](http://127.0.0.1:8080/docs). Use `mcp` instead of `serve` for local MCP over stdio. The Rust runtime supports detection, redaction, request-scoped pseudonyms, JSON masking and batches. See the [Rust guide](rust/README.md) for portable builds, examples and [differences from Python](rust/README.md#known-gaps).

The performance figures and detection rules below describe the Python reference implementation. Both runtimes can miss personal data.

## What it detects

| Type | Found by | Example |
| --- | --- | --- |
| `FIRST_NAME`, `LAST_NAME` | model, then a splitting rule | Laura, Becker |
| `ORGANIZATION` | model | Nordwind GmbH |
| `STREET`, `LOCATION` | model | Hauptstraße 12, Köln |
| `ZIP` | country patterns next to an address part, plus the model | 50667, NW1 6XE |
| `PHONE` | Google's libphonenumber (`phonenumbers`), patterns, plus the model | +49 30 1234567, 0171 3920045 |
| `EMAIL` | pattern | laura@nordwind.de |
| `IBAN` | pattern + mod-97 checksum | DE89 3704 0044 0532 0130 00 |
| `CREDIT_CARD` | pattern + Luhn checksum | 4111 1111 1111 1111 |
| `IP_ADDRESS` | pattern (IPv4, IPv6) | 192.168.0.12, 2001:db8::8a2e:370:7334 |
| `NATIONAL_ID` | pattern + check digit or letter: Spanish DNI/NIE, French NIR, Belgian national register number, Swiss AHV, German pension insurance number, Austrian social insurance number, German identity card and passport number; any document number after "Reisepass", "passport", "Führerschein" | 12345678Z, 756.1234.5678.97, 15 070649 C 103 |
| `TAX_ID` | pattern + check digit: German tax ID (Steuer-ID), German, Austrian, French and Swiss VAT numbers; German tax number after "Steuernummer" | 86 095 742 719, DE136695976, CHE-116.281.710 |
| `VEHICLE_ID` | pattern: vehicle identification number (17 characters, no I, O or Q, ends in four digits) | WVWZZZ1JZ3W386752 |
| `DATE_OF_BIRTH` | a date right after a birth keyword ("geb.", "born", "née le", "fecha de nacimiento", "*") | geb. 12.03.1985 |
| `LICENSE_PLATE` | pattern: German "B-MW 507" and French "AB-123-CD"; other formats after "Kennzeichen", "registration", "matrícula" | B-MW 507 |
| `CUSTOMER_ID` | a number right after "Kundennummer", "customer number", "Vertragsnummer", "numéro client" and similar | Kundennummer: 4711-2234 |
| `CREDENTIAL` | a value after "Passwort", "password", "PIN", "Benutzername"; API keys, tokens and private keys by shape | Passwort: Sommer2024! |

Since v0.8 the tagger and the rules also cover French and Spanish (France, French-speaking Switzerland, Belgium,
Spain): phone formats, postcodes, legal forms (SARL, Sàrl, SRL, ASBL, S.L. …), titles, surname-first names and company
registration numbers, which are kept from being read as phone numbers. See [French and Spanish](#french-and-spanish).

## Quick start

```bash
pip install "git+https://github.com/ncserny/betterprivacy-tarnkappe"
```

The model files come with the package (about 60 MB). For the HTTP API add the extra:
`pip install "tarnkappe[api] @ git+https://github.com/ncserny/betterprivacy-tarnkappe"`.

### In Python

```python
from tarnkappe import Detector

detector = Detector()

detector.detect("Call Thomas Weber on +49 30 1234567")
# [{'type': 'FIRST_NAME', 'start': 5, 'end': 11, 'score': 1.0, 'source': 'model', 'text': 'Thomas'},
#  {'type': 'LAST_NAME',  'start': 12, 'end': 17, ...},
#  {'type': 'PHONE',      'start': 21, 'end': 35, 'score': 1.0, 'source': 'regex', ...}]

detector.redact("Call Thomas Weber on +49 30 1234567")
# 'Call [FIRST_NAME] [LAST_NAME] on [PHONE]'
```

`detect(text, min_score=None, split_names=True)`: by default each entity type uses its own threshold from
`tarnkappe/model/thresholds.json`, tuned to favour finding PII over avoiding false alarms. Pass `min_score` (0 to 1) to use one
threshold for all types: higher flags less, lower flags more. With `split_names=False` people are returned as one `PERSON` entity.

National phone formats are recognised for Germany, Austria, Switzerland, the UK, the US, France, Spain and Belgium by default
(`Detector(phone_regions=("DE", "FR", ...))` changes that); international `+..` numbers always are.

### Python HTTP API

```bash
uvicorn tarnkappe.api:app --port 8000
# or, from a clone: docker build -t tarnkappe . && docker run -p 8000:8000 tarnkappe
```

```bash
curl -s localhost:8000/v1/detect -H 'content-type: application/json' \
  -d '{"text": "Hi, I am Laura Becker from Nordwind GmbH, laura@nordwind.de", "redact": true}'
```

```json
{
  "has_pii": true,
  "entities": [
    {"type": "FIRST_NAME",   "text": "Laura",             "start": 9,  "end": 14, "score": 0.9998, "source": "model"},
    {"type": "LAST_NAME",    "text": "Becker",            "start": 15, "end": 21, "score": 0.9998, "source": "model"},
    {"type": "ORGANIZATION", "text": "Nordwind GmbH",     "start": 27, "end": 40, "score": 0.9484, "source": "model"},
    {"type": "EMAIL",        "text": "laura@nordwind.de", "start": 42, "end": 59, "score": 1.0,    "source": "regex"}
  ],
  "redacted": "Hi, I am [FIRST_NAME] [LAST_NAME] from [ORGANIZATION], [EMAIL]",
  "took_ms": 1.2
}
```

| Endpoint | Body | Returns |
| --- | --- | --- |
| `POST /v1/detect` | `text` (up to 100,000 characters), optional `redact`, `min_score` | entities with character offsets, optional redacted text |
| `POST /v1/detect/batch` | `texts` (up to 256), optional `redact`, `min_score` | one result per text |
| `GET /healthz` | | `{"status": "ok"}` |

Interactive API docs are served at `/docs`. The service has no authentication or rate limiting;
add both before exposing it to the internet.

## Sharing names across one scan

One person's scan covers many pages that mention the same few companies. `detect_scan` runs the detector on all
pages, collects every company found with a legal suffix ("appstretto UG"), and then matches the bare name
("appstretto") on every page. Known names, such as the employers in the person's profile, can be passed in as well.

The scanned person's own name is known before any page is read. Pass it as `profile_names` and it is found
everywhere: alone in a headline, in capitals, or inside a domain name. It is not matched right after an "@".

```python
from tarnkappe import Detector, detect_scan

results = detect_scan(Detector(), page_texts, profile_companies=["Nordwind Logistik"],
                      profile_names=["Jana Beispiel"])                            # one entity list per page
Detector().detect(text, known_companies=["Nordwind Logistik"])                          # or for a single text
```

Other company names are shared in the same way, but only when the company check accepted them on two different
pages, so one wrong guess is not spread across the scan. `detect_scan`
passes other arguments on to `detect`, so `detect_scan(det, pages, profile="pages", profile_names=[...])` is the
recommended call for a scan.

No external database is involved. On the four other people's scans, sharing names raised companies found from 75% to
82%, and `profile_names` raised persons found from 95% to 100%. See [RESULTS.md](RESULTS.md).

## How it works

1. **Patterns, checksums and libphonenumber** catch structured identifiers: email, IBAN, cards, IP addresses, phone numbers.
   Postcodes are matched by country pattern; plain numbers only count next to a detected street or city or after a keyword such as "PLZ".
2. **A 2.5M-parameter neural tagger** reads the text once and labels each word. It combines pretrained word
   vectors, hashed word embeddings and a character CNN, followed by a two-layer BiGRU. It is exported to ONNX and quantised to int8.
3. **A rule** splits each detected person into first and last name, using titles ("Herr", "Dr."), name particles ("van der") and a first-name list.
4. **A rule** marks "<Name> GmbH", "<Name> UG", "<Name> Ltd", "<Name> SRL" and other legal forms as a company.
5. **A second check on companies** (`profile="pages"` only): a small classifier looks at each company detection
   with features the tagger weighs poorly (how often its words are part of company names elsewhere, how common they
   are, capitalisation, the words around it, whether it is a whole short line) and drops the unlikely ones.

The tagger reads line breaks, so menu entries, list rows and headings stay separate, and no detection runs across a line.
Pattern and rule hits win over model hits where they overlap. Background and design choices are in [docs/RESEARCH.md](docs/RESEARCH.md).

## Accuracy and speed

Measured with `python bench.py`, one thread, shipped int8 model. Full output and notes: [RESULTS.md](RESULTS.md).
Rows marked v0.7 use test data that is not in this repository and were not re-run for v0.8.

**Share of personal data found** (an item counts as found if any detection overlaps it):

| Test | Found | Clean test? |
| --- | --- | --- |
| Persons in English web text (UNER EWT test) | 96.2% | yes |
| Persons in German Wikipedia/news (GermEval 2014 test) | 96.0% | yes |
| Persons in tweets (Broad Twitter Corpus test) | 86.3% | yes |
| Persons in social-media text (WNUT 2017 test) | 88.6% | yes |
| All PII in Microsoft Presidio sentences, templates unseen in training | 96.8% (95.1% of detections are real) | not for phones and postcodes |
| All PII on 60 real French, Swiss, Belgian and Spanish pages (888 items) | 97.2% (86.0% of detections are real) | partly (see [French and Spanish](#french-and-spanish)) |
| All PII in the hand-written challenge set (`eval/challenge_v1.txt`) | 98.6% (92.1% of detections are real) | not for phones and postcodes |
| v0.7: companies in English Wikipedia articles about companies (109, companies never seen in training) | 82.6% | yes |
| v0.7: European phone numbers in 40 countries, 20 formats (1,000 synthetic test sentences) | 99.2% (no false phone hits) | yes |

On the Presidio set: email, IBAN and IP 100%, person 99%, organisation 98.5%, street address 97%, credit card 97%,
city/country 93%, phone 88%, postcode 85%. v0.5 widened the phone and postcode rules after looking at Presidio
misses (v0.4: phone 63%, postcode 33%), so these two figures are not clean. The European phone test is: the rules were
tuned on its training split, and the 99.2% is from its held-out test split (v0.4: 89.0%).

**On real scanned web pages** (`pages` profile, each scan processed with `detect_scan` and the scanned person's name).
These snippets are private and were labelled up to v0.7; v0.8 has not been measured on them yet:

| | Persons found | Person detections correct | Organisations found | Organisation detections correct |
| --- | --- | --- | --- | --- |
| **v0.7**, largest fresh test: 45 snippets from five new scans, never tuned on (141 organisations, 60 persons) | 100% | 92% | **88%** | **90%** |
| v0.6 on the same 45 snippets | 100% | 92% | 87% | 90% |
| v0.7, fresh test: 18 snippets, never tuned on (48 organisations, 17 persons) | 100% | 100% | **71%** | **97%** |
| v0.6 on the same 18 snippets | 100% | 100% | 56% | 96% |
| v0.7 with a fix found on that test, same 18 snippets | 100% | 100% | 77% | 97% |
| v0.7 on all 203 labelled snippets (mostly used for tuning) | 99% | 91% | 82% | 88% |
| v0.6 on the same 203 snippets | 99% | 90% | 73% | 88% |
| **v0.6**, fresh test: 26 snippets from seven scans, never tuned on (38 organisations, 5 persons) | 4 of 5 | 4 of 8 | **68%** | **90%** |
| v0.5 on the same 26 snippets | 4 of 5 | 4 of 8 | 63% | 80% |
| v0.6 on all 159 earlier snippets (used for tuning) | 99.5% | 91% | 77% | 86% |
| v0.5 on the same 159 snippets | 98% | 91% | 71% | 82% |
| **v0.5 (before its last two fixes)**, fresh test: 57 snippets from five scans, never tuned on | 99% | 85% | **67%** | 79% |
| v0.4 on the same 57 snippets | 99% | 85% | 66% | 79% |
| v0.5 as released, same 57 snippets (now used for tuning) | 97% | 89% | 74% | 76% |
| **v0.4**, fresh test: 21 snippets from six scans, never tuned on | 100%* | 93% | 62% | **87%** |
| v0.3 on the same 21 snippets | 100% | 96% | 62% | 62% |
| v0.4 after a one-line fix seen in that test ("GUG" as a legal form) | 100%* | 93% | 67% | 88% |
| v0.4, four other people's scans (38 snippets, used for tuning) | 100% | 87% | 67% | 81% |
| v0.4, owner's scan (27 snippets, used for tuning) | 96% | 86% | 85% | 81% |

\* One of 29 marked names was not found: a two-character mark that is most likely a labelling slip.

Since v0.6 "organisation" means anything a person can work for or belong to: companies, public bodies, media,
universities, clubs, parties and associations, but not products or apps (see [eval/README.md](eval/README.md)).

**What v0.7 changed:** rules only, same model as v0.6. A list of about 250 well-known organisations
(`tarnkappe/model/institutions.txt`: parties, broadcasters, newspapers, public bodies, chambers, associations, and
companies whose name is also the platform's) is matched case-sensitively in the `pages` profile; ambiguous names count
only next to another organisation. A lone lower-case or all-capitals word the tagger took for a person becomes a
company candidate. A name shared across a scan from a legal form ("Example GmbH") is no longer dropped where the
tagger found the same name itself (a bug since v0.4). Political news is over-represented in the 18-snippet test and
the list covers it well, so 71% is likely on the high side for other pages.

**What v0.6 changed:** a retrained tagger. It learned from 5,500 more Wikipedia paragraphs about companies (3,500 of
them German) and 12,000 generated sentences where organisation names without a legal form stand where persons
usually stand ("X steigt bei Y ein", "said X, chief executive of Y", "Name, Firma, Stadt" lists). A name after a
job title and "at"/"bei" ("Director of Digital Strategy at …") is now read as the employer. On the clean 26-snippet
test, organisations found rose from 63% to 68% and correct detections from 80% to 90%; on 109 unseen Wikipedia
companies from 70.6% to 82.6%. The 26 snippets hold only 38 organisations and 5 persons, so the persons columns say
little; v0.6 marks some product names (a sofa model, a CI service) as persons there.

**What v0.5 changed for companies:** little, measured honestly. A context rule ("worked at X", "bei X", "Agentur X")
looked strong on the 21 snippets it was tuned on (86% found) but added one point on 57 new ones. The released version
also shares a company name across a scan once the company check accepted it on two pages, and turns a one-word
"person" such as "Porsche" or "Lufthansa" into a company when the lexicon mostly knows it as one. On the 57 snippets,
now development data, that gives 74% found and 76% correct; a clean figure needs the next labelled batch. Most
remaining misses are brands the tagger never proposes (a software tool, an agency name, small startups).

**What v0.4 changed for companies:** far fewer false company flags. On the fresh test v0.3 flagged eight words that are
not companies (a medical field, software tool names, a user name, an abbreviation and others); v0.4 flags two. It does
not yet find more companies: well-known brand names written without a legal form are still often missed. 21 companies
is a small sample, so read these as rough figures.

Persons are found reliably on real pages. Strict F1 for persons is 0.75 to 0.77 on edited text and 0.53 on WNUT; the
default thresholds favour recall over exact boundaries. Details: [RESULTS.md](RESULTS.md).

### Two threshold sets

```python
det.detect(text)                     # default: find as much as possible, also in tweets and chat
det.detect(text, profile="pages")    # web pages: fewer menu words and product names flagged, company check on
```

Use `profile="pages"` for scanned web pages, together with `detect_scan`. Keep the default for chat and social-media
text: with the `pages` profile only about 57 to 60% of persons in tweets are found.

| Speed and size | |
| --- | --- |
| Short text (17 tokens) | 1.2 ms median, 4.3 ms at p99 (v0.8 on a laptop; v0.7 measured 1.5 ms on 2 server cores) |
| Throughput per core | about 700 texts per second |
| Long pages | about 12,000 to 14,000 tokens per second: 73 ms for 1,070 tokens |
| Memory, start-up | about 200 MB (v0.7: 310 MB), under 1 s |

## How it is checked by hand

Besides the public benchmarks, the model is tested on texts that a person has labelled. A small labelling page shows
each text with the model's guesses already marked; the reviewer taps words to correct persons and companies, and the
corrected labels are scored against the model with `python bench.py --testset <file>`.

| German imprint | Informal German post |
| --- | --- |
| ![Labelling page showing a German imprint with company, person, address, phone and email marked](docs/images/labelling-imprint.png) | ![Labelling page showing an informal German post with first names and a café marked](docs/images/labelling-social.png) |

Purple marks are persons, orange marks are companies, dotted green marks are other types the model found (address,
postcode, phone, email). Both texts shown are invented examples. The same page was used to label 65 snippets from
five real BetterPrivacy scans (the owner's and four other people's, with their consent); those texts are private and not
in this repository, and their results are in [RESULTS.md](RESULTS.md).
These hand labels are used for testing, not for training.

## Release bar

`eval/release_bar.json` holds the bar a version must meet on a **hand-checked test set of real pages**
before it is called production-ready: persons found 95%, email and IBAN 99%, phone 95%, street and postcode 90%,
location 85%, organisation 80%, and at least 85% of detections real.

Status for v0.8.2: **met on 60 real French, Swiss, Belgian and Spanish pages** (888 items, 97.2% found, 86.0% of
detections real; see [French and Spanish](#french-and-spanish)) and on the English/German challenge set. The private
English/German scan snippets below have not been re-run with v0.8.

Status for v0.7: **met for persons and organisations on the largest clean test.** On 45 snippets from five new
consenting people's scans, never used for tuning (141 organisations, 60 persons), v0.7 finds 87.9% of organisations
(bar 80%; 95% range about 83–93%) with 89.9% of its organisation detections correct (bar 85%), and 100% of persons
with 92.1% of person detections correct. These pages are mostly business profiles and press releases. On a smaller
clean test dominated by blog and political news text (18 snippets) organisations found was 71%, so expect lower
figures on such pages. Phones, postcodes and addresses are not hand-labelled on real pages yet.
Details are in [RESULTS.md](RESULTS.md); see [eval/README.md](eval/README.md) for how to score against the bar
(`python bench.py --testset <file> --gate`).

## Long pages

Texts of any length are accepted. Internally a long text is processed in windows of at most 320 tokens, cut at line
or sentence ends, so the model always sees inputs of the lengths it was trained on and memory use stays flat. Time
grows in proportion to length. The HTTP API accepts up to 100,000 characters per text.

## French and Spanish

Since v0.8 the shipped tagger is trained on English, German, French and Spanish, and the patterns and rules cover
France, French-speaking Switzerland, Belgium and Spain (see [What it detects](#what-it-detects)). It is built from
public data only by `scripts/build_four_languages.sh`. The word vectors for four languages make the package about
30 MB larger (52 MB of vectors, against 25 MB). Since v0.8.1 it needs about 200 MB of memory (v0.7: 310 MB, v0.8.0:
440 MB). If you need the smaller
English/German model, install v0.7.2: `pip install "git+https://github.com/ncserny/betterprivacy-tarnkappe@v0.7.2"`.

| Test | v0.7 (English/German tagger, v0.8 rules) | v0.8.2 |
| --- | --- | --- |
| 60 real French/Spanish pages (888 items): items found | 89.6% | **97.2%** |
| same: organisations / places / postcodes found | 77.2% / 86.7% / 89.8% | **93.1% / 98.3% / 94.9%** |
| same: detections that are real PII (precision) | 68.7% (bar 85%: fail) | **86.0%** (pass) |
| English/German challenge set: release bar | pass | pass (streets 93.8%, precision 92.1%) |
| Strict F1, English web text / tweets / German news | 0.646 / 0.601 / 0.687 | **0.668 / 0.618 / 0.715** |
| Strict F1, social media / German PUD | 0.440 / 0.694 | **0.466 / 0.733** |
| Presidio PII found (English templates) | **97.4%** | 96.8% |
| Presidio organisations found | 97.0% | **98.5%** |
| Persons in WikiNER French / Spanish test (strict F1) | – | 0.86 / 0.86 |

How to read it:

- The real French/Spanish pages (France 15, Romandy 14, Belgium 15, Spain 16: legal notices, team pages, directory
  profiles, press, news) were collected and labelled for this test and never used for training. They hold real
  personal data and are not in the repository (`eval/real_fres_v1.txt`, git-ignored). The labels were made with AI
  assistance and a rule-by-rule check, not by a second human; some of the French/Spanish rules were written after
  reading the same pages, so they favour these pages somewhat. Treat it as a first real test, not a final one.
- The thresholds are v0.7's. `scripts/tune_thresholds.py` on development data chose higher STREET, ORG and LOCATION
  thresholds, which raised precision on the French/Spanish pages to 88.8% but dropped streets on the challenge set to
  87.5%. v0.7's thresholds were kept after seeing both results.
- v0.8.0 and v0.8.1 were weaker than v0.7 on English organisations (Presidio 92.6% against 97.0%) and German news
  (0.02 to 0.03 lower strict F1). v0.8.2 fixes both by retraining: the English and German hand-labelled corpora are
  shown twice per epoch, the French/Spanish WikiNER sentences (automatic labels) are cut from 15,000 to 10,000 per
  language, and the layer that reads the word vectors is wider (256 instead of 160). See
  [RESULTS.md](RESULTS.md#v082-english-organisations-and-german-recovered). French/Spanish WikiNER test F1 drops by
  about 0.01. The private English/German scan snippets in [Accuracy and speed](#accuracy-and-speed) have not been
  re-run with v0.8.

## Limits

- **Organisations without a legal form** are often missed on real pages (88% found on business pages and 71% on political news in clean tests). Small startup and event brands with no context, and domain-style names ("example.fm"), are missed most; job-title fragments are sometimes marked as organisations.
- **Weaker on informal text.** On social-media text it finds about 83 to 85% of persons and under half of its person detections there are right; GLiNER2-PII finds about 96% with a similar error rate.
- **Four languages.** English, German, French and Spanish (France, Romandy, Belgium, Spain). Dutch, Italian and other
  languages are not trained; Belgian Dutch-language pages and Swiss German pages get only the German or the pattern rules.
- **Weak spots:** nicknames and lower-case names in social-media text, phone numbers from countries outside the configured regions when no word like "Tel." or "contact" stands next to them, postcodes in free text without an address around them.
- **More false alarms than v0.2,** by design: the thresholds trade precision for recall.
- **It will miss things.** Treat it as a data-minimisation aid, not as a guarantee of anonymisation or of legal compliance.

## Train and evaluate

```bash
git clone https://github.com/ncserny/betterprivacy-tarnkappe && cd betterprivacy-tarnkappe
pip install -e ".[train,api]"
bash scripts/fetch_data.sh        # downloads the public corpora into data/
python train.py                   # public corpora only: about 35 minutes on 2 CPU cores; writes tarnkappe/model/
python scripts/tune_thresholds.py # re-tune per-type thresholds on dev data; writes tarnkappe/model/thresholds.json
python bench.py                   # samples, accuracy, PII recall, release bar, latency
python -m pytest tests
```

The shipped v0.8 model is built from public data only by one script (several hours on a laptop CPU; the teacher
labelling is most of it). It writes `data/model4/`; copy the model files from there into `tarnkappe/model/`.

```bash
pip install gliner2 transformers pyarrow huggingface_hub spacy scikit-learn skl2onnx
bash scripts/fetch_data.sh                 # adds WikiNER and MultiCoNER for French and Spanish
bash scripts/build_four_languages.sh
```

Up to v0.7 the model covered English and German and was trained like this (about three hours on 2 CPU cores in all):

```bash
pip install gliner2 pyarrow huggingface_hub
# one German and one English file of https://huggingface.co/datasets/wikimedia/wikipedia (config 20231101.de / .en)
python scripts/wiki_snippets.py <de.parquet> data/wiki_de.txt && python scripts/wiki_snippets.py <en.parquet> data/wiki_en.txt
cat data/wiki_de.txt data/wiki_en.txt > data/wiki_snippets.txt
python scripts/distil_label.py data/wiki_snippets.txt data/wiki_gliner2.jsonl --teacher gliner2-plain --threshold 0.3
python scripts/build_distilled.py data/wiki_gliner2.jsonl data/distilled_pages.jsonl
python scripts/company_examples.py companies.csv data/company_pages.jsonl --split train --noise --n 10000
python train.py --extra data/distilled_pages.jsonl data/company_pages.jsonl
# v0.6 adds company paragraphs and brand sentences:
python scripts/distil_label.py data/wiki6_all_snippets.txt data/wiki6_gliner2.jsonl --teacher gliner2-plain --threshold 0.3
python scripts/build_distilled.py data/wiki6_gliner2.jsonl data/distilled6.jsonl --lists 2000
python scripts/brand_examples.py companies.csv data/brand_pages.jsonl --names company_names.txt --n 12000
python train.py --extra data/distilled_pages.jsonl data/company_pages4.jsonl data/distilled6.jsonl data/brand_pages.jsonl
python scripts/build_org_lexicon.py && python scripts/train_orgcheck.py data/wiki2_gliner2.jsonl data/company_pages.jsonl
```

`companies.csv` is a list of company names with a `company_name` column. v0.4 used a CC0 sample of about 10,000
European and US companies from [CompanyData.com's public datasets](https://github.com/companydatacom/public-datasets)
plus the constituents of the STOXX Europe 600 and the S&P 500 as listed on Wikipedia; a fifth of each list is held out
for testing. `wiki2_gliner2.jsonl` is a second, smaller set of Wikipedia paragraphs labelled the same way as the first.

`python bench.py --spacy` adds the spaCy baselines (needs `spacy` and its `sm`/`md` models for English and German).
`tarnkappe/model/vectors.npz` is included; `scripts/export_vectors.py` rebuilds it from spaCy's medium models.

## Repository layout

| Path | What |
| --- | --- |
| [rust/](rust/README.md) | Rust CLI, REST API, MCP server and LiteLLM guardrail |
| `tarnkappe/detect.py` | Runtime: patterns, ONNX model, name splitting, redaction |
| `tarnkappe/scan.py` | Scan-level matching: share company names between the pages of one scan, and find the scanned person's own name |
| `tarnkappe/orgcheck.py` | Second check on company detections (features + a small gradient-boosted classifier in ONNX) |
| `tarnkappe/features.py` | Tokeniser, features, word vectors, tag conversion (numpy only) |
| `tarnkappe/data.py` | Synthetic data generator; train and test names and templates are kept disjoint |
| `tarnkappe/corpora.py` | Loaders for the public corpora |
| `train.py` | Training, evaluation, ONNX export and quantisation |
| `tarnkappe/api.py` | FastAPI service |
| `bench.py` | Benchmark |
| `tarnkappe/model/` | Trained model files and the [model card](tarnkappe/model/README.md) |
| `docs/RESEARCH.md` | Research notes: existing models, design, data |
| `eval/` | Challenge test set, release bar, loader for hand-checked test sets |
| `scripts/tune_thresholds.py` | Per-type threshold tuning on development data |
| `scripts/prelabel.py` | Pre-labels raw pages for hand-checking |
| `scripts/distil_label.py` | Labels text with a teacher model (spaCy, GLiNER, GLiNER2-PII) for distillation |
| `scripts/compare_gliner.py` | Tarnkappe next to GLiNER and GLiNER2-PII on the same texts |
| `scripts/company_examples.py` | Page-like training and held-out test examples from a list of company names |
| `scripts/brand_examples.py` | v0.6 sentences with organisation names without a legal form in running text |
| `scripts/build_four_languages.sh` | v0.8: builds the English/German/French/Spanish model from public data |
| `scripts/eval_wikico.py`, `scripts/eval_phone_csv.py` | Recall on Wikipedia company excerpts and on a phone-number CSV (data not in the repository) |
| `scripts/build_org_lexicon.py`, `scripts/train_orgcheck.py` | Word statistics and training for the company check |
| `scripts/eval_company_test.py` | Scores a model on held-out company names |
| `next/finetune_encoder.py` | Fine-tuning a pretrained transformer encoder. **Not run yet.** |

## Licence

- **Code** (everything outside `tarnkappe/model/`): [Apache License 2.0](LICENSE).
- **Model weights** (`tarnkappe/model/tagger.onnx`, `tarnkappe/model/tagger.int8.onnx`): [CC BY-SA 4.0](tarnkappe/model/LICENSE),
  because part of the training data (UNER English EWT and Wikipedia text) is CC BY-SA 4.0. Commercial use is allowed;
  if you publish modified weights they must carry the same licence and the credits.
- Training-data credits and the licences of the other files in `tarnkappe/model/`: [NOTICE](NOTICE) and the [model card](tarnkappe/model/README.md).
