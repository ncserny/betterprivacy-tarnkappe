# BetterPrivacy Python SDK

Python 3.10+ with no runtime dependencies. From the repository root run
`python -m pip install ./sdk/python`. Set `BETTERPRIVACY_API_KEY` in your server environment
using a [project key](https://betterprivacy.me/developers/keys).

```python
from betterprivacy import BetterPrivacy

bp = BetterPrivacy()
print(bp.redact("Email demo@example.org")["text"])  # Email [EMAIL]
print(bp.batch(["demo@example.org", "demo@example.org"], "pseudonymize"))
print(bp.redact_json({"email": "demo@example.org"})["data"])
```

For local inference use `BetterPrivacy(base_url="http://127.0.0.1:8080", api_key=local_key)`.
The default socket timeout is 10 seconds. Catch `BetterPrivacyError` and inspect
`exc.status` for HTTP failures. Each method makes one request.
