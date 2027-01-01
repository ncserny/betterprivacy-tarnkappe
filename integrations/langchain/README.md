# BetterPrivacy for LangChain

Mask text before calling a model or creating embeddings. Requires Python 3.10+ and LangChain Core 1.x. Install the [PyPI package](https://pypi.org/project/betterprivacy-langchain/).

```sh
python -m pip install betterprivacy-langchain==0.2.0
```

For development, install from GitHub with Git available. Pin a reviewed commit in place of main for repeatable builds.

```sh
python -m pip install "betterprivacy-langchain @ git+https://github.com/ncserny/betterprivacy-tarnkappe.git@main#subdirectory=integrations/langchain"
```

Set BETTERPRIVACY_API_KEY in your environment using a [test key](https://betterprivacy.me/developers/keys). Use invented text only with the hosted preview. For a local service pass an explicit loopback base_url and local API key to BetterPrivacy.

## Redact prompts

```python
from betterprivacy import BetterPrivacy
from betterprivacy_chain import redact_text
from langchain_core.runnables import RunnableLambda

bp = BetterPrivacy()
chain = redact_text(bp) | RunnableLambda(lambda text: text)
assert chain.invoke("Email demo@example.org") == "Email [EMAIL]"
```

Replace the identity function with a model or prompt template. Only provide strings. Redaction completes before downstream calls. LangChain supports invoke, ainvoke, batch and abatch. Each input makes a separate SDK call. Set max_concurrency in your runnable config to limit simultaneous calls. Async invocations use worker threads.

## Prepare documents for retrieval

```python
from betterprivacy_chain import BetterPrivacyDocumentTransformer
from langchain_core.documents import Document

docs = [Document(page_content="Contact demo@example.org", metadata={"source": "private"})]
clean = BetterPrivacyDocumentTransformer(bp).transform_documents(docs)
assert clean[0].page_content == "Contact [EMAIL]"
assert clean[0].metadata == {} and clean[0].id is None
```

Transform before splitting or embedding. Only index clean documents. Original IDs and metadata are discarded. Add a new opaque identifier if required. The transformer supports atransform_documents and makes one request per document.

## Restore a single reply

```python
from betterprivacy_chain import protected_chain
from langchain_core.messages import AIMessage

echo = RunnableLambda(lambda masked: AIMessage(content=masked))
reply = protected_chain(bp, echo).invoke("Email demo@example.org")
assert reply == "Email demo@example.org"
```

Use a plain chat model without tools. The SDK creates temporary placeholders and restores matching placeholders locally once within five minutes. The mapping closes even on failure. Only display the restored reply to an authorized caller. This adapter buffers the response, rejects tool calls and does not handle chat history or multimodal input.

## Let an agent check skills, web pages and breaches

```python
from betterprivacy_chain import check_tools

tools = check_tools(bp)  # check_skill, check_trackers, search_breaches
verdict = tools[0].invoke({"input": "npx -y some-package"})
print(verdict["level"], verdict["score"], [f["title"] for f in verdict["findings"]])
```

Pass the list to `model.bind_tools(tools)` or to your agent. The tools need the hosted API and a project key; a local Tarnkappe does not have them. Each call makes one request and counts once against the project quota. A skill check can take over a minute. The result holds the level, the score, the summary and each finding's severity, category and title. Text quoted from the checked skill or page is left out: it can hold instructions written for a model. A clean level means no known trick was found, not that the content is safe. The breach list names organisations only and cannot tell whether a particular person is affected. Request errors and malformed results raise exceptions.

## Privacy and testing

Disable tracing, prompt logging, callbacks that capture inputs and external memory before using sensitive data. The outer runnable sees raw text and can emit restored text. The configured BetterPrivacy service receives original inputs. Detection can miss data. A valid zero count may leave input unchanged. Request errors propagate. Never configure a fallback that sends the original to the model.

From this directory run `python -m pip install .` and `python -m unittest -v`. The tests use simulated provider responses and the SDK’s local restoration logic.
