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

## Reversible masking

```python
protected = bp.protect("Send a receipt to demo@example.org")
try:
    reply = call_your_model(protected.text)  # Return a complete text response
    display_text = protected.restore(reply)
finally:
    protected.close()
```

The detector receives the original input. Use a local endpoint for offline detection.
Only send `protected.text` to the model. The mapping stays in the Python process.
Restoration substitutes exact tokens once per response, with a five-minute deadline.
Close the object to release its mapping immediately on cancellation. Keep restored
text within the original user's session. Detection can miss personal data.
