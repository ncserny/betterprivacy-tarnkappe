# BetterPrivacy for LlamaIndex

Use a text-only transformation to mask personal data before splitting documents or creating embeddings. Requires Python 3.11+ and LlamaIndex Core 0.14.26 or later in the 0.14 series.

```sh
python -m pip install "betterprivacy-llamaindex @ git+https://github.com/ncserny/betterprivacy-tarnkappe.git@main#subdirectory=integrations/llamaindex"
```

Set BETTERPRIVACY_API_KEY in your environment using a [test key](https://betterprivacy.me/developers/keys). Use invented text only in the hosted preview. The configured service receives the original input. For local processing use BetterPrivacy with a loopback base_url and an explicit local api_key.

## Try it without an embedding provider

```python
from betterprivacy import BetterPrivacy
from betterprivacy_llamaindex import BetterPrivacyRedactor
from llama_index.core import Document
from llama_index.core.ingestion import IngestionPipeline

redact = BetterPrivacyRedactor(BetterPrivacy())
pipeline = IngestionPipeline(transformations=[redact], disable_cache=True)
doc = Document(text="Email demo@example.org", metadata={"source": "private"})
clean, = pipeline.run(documents=[doc])
assert clean.text == "Email [EMAIL]"
assert clean.metadata == {} and clean.id_ != doc.id_
```

For async ingestion use `await pipeline.arun(documents=[doc])`. The async transform runs the synchronous SDK in a worker thread. Use one worker. This example makes one redaction request per input.

## Let an agent check skills, web pages and breaches

```python
from betterprivacy_llamaindex import check_tools

tools = check_tools(BetterPrivacy())  # check_skill, check_trackers, search_breaches
verdict = tools[0].call(input="npx -y some-package").raw_output
print(verdict["level"], verdict["score"], [f["title"] for f in verdict["findings"]])
```

Pass the list to your agent's `tools`. The tools need the hosted API and a project key; a local Tarnkappe does not have them. Each call makes one request and counts once against the project quota. A skill check can take over a minute. The result holds the level, the score, the summary and each finding's severity, category and title. Text quoted from the checked skill or page is left out: it can hold instructions written for a model. A clean level means no known trick was found, not that the content is safe. The breach list names organisations only and cannot tell whether a particular person is affected. Request errors and malformed results raise exceptions.

## Indexing boundaries

- Run this stage separately before attaching a document store, embedding model or vector store. Pass only the resulting nodes to subsequent stages. Disable tracing and input logging on the raw stage.
- Each result is a new TextNode. Old IDs, metadata, relationships and existing embeddings are discarded. Add an opaque stable identifier downstream if you need deduplication. Repeated runs create fresh IDs.
- Only plain text Document and TextNode inputs are supported. Images, tools, query text and generated replies are outside the scope of this transformation.
- Request errors and malformed results raise exceptions. Do not retry with unredacted input downstream. A valid zero count can pass unchanged text through. Review results for missed information.

Run `python -m pip install .` and `python -m unittest -v` in this directory to test with simulated SDK responses.
