"""Run from a clean installation against the authenticated Rust server."""
import os
from betterprivacy import BetterPrivacy, BetterPrivacyError

url = "http://127.0.0.1:18083"
client = BetterPrivacy(base_url=url, api_key=os.environ["TARNKAPPE_API_KEY"])
email = "demo@example.org"
assert client.detect("📩 " + email)["entities"] == [{"type": "EMAIL", "start": 2, "end": 18}]
assert client.redact(email) == {"text": "[EMAIL]", "count": 1}
assert client.pseudonymize(email)["text"] == "[EMAIL_1]"
assert client.redact_json({"email": email, "id": 42})["data"] == {"email": "[EMAIL]", "id": 42}
assert client.batch([email, email], "pseudonymize")["texts"] == ["[EMAIL_1]"] * 2
for instance, payload, expected in [(BetterPrivacy(base_url=url), [email], 401), (client, [], 422)]:
    try:
        instance.batch(payload)
    except BetterPrivacyError as exc:
        assert exc.status == expected and email not in str(exc)
    else:
        raise AssertionError("Expected HTTP failure")
print("Python SDK passed")
