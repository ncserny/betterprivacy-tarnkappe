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
        assert ("API key" if expected == 401 else "input type") in str(exc)
    else:
        raise AssertionError("Expected HTTP failure")
print("Python SDK passed")

original = "📩 " + email + ", " + email
first = client.protect(original)
second = client.protect(original)
assert email not in first.text and first.text != second.text
assert first.text.split(", ")[0][2:] == first.text.split(", ")[1]
assert first.restore(first.text + second.text) == original + second.text
second.close()
for item in (first, second):
    try:
        item.restore(item.text)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected closed mapping")
