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

## Skill check, tracker check, breaches and usage

These four use the hosted API; a local Tarnkappe answers them with 404.

```python
check = bp.skill_check("npx -y some-package")  # or skill text, a link, an MCP server address
print(check["level"], check["score"], [f["title"] for f in check["findings"]])

page = bp.tracker_check("https://example.com")
print(page["level"], [f'{t["name"]} ({t["company"]})' for t in page["trackers"]])

found = bp.breaches("hospital", country="DE", since="2026-12-01")
print(found["total"], [f'{b["disclosed_on"]} {b["org"]}' for b in found["breaches"]])

usage = bp.usage()  # costs no request
```

- `skill_check` reads the input and never runs it. It sends the text base64-encoded, so a
  skill that contains attack commands is not stopped by a firewall on the way. A score of 0
  means no known trick was found, not that the content is safe. Up to about 48 KiB of text.
- `tracker_check` opens the page once and reads it. Tags that other scripts add later are
  not seen.
- `breaches` lists organisations, newest first. It holds no personal data and cannot tell
  whether a particular person is affected. Filters: `q`, `country`, `sector`, `basis`,
  `data`, `since`, `lang` (en, de, fr, es) and `limit` (1 to 100, default 25).
  Where known, an entry also has the organisation's `domain`, when the breach happened
  (`occurred_on`, a month or a day) and how exposed `passwords` were stored (`plain`,
  `weak`, `strong` or `unknown`).
- The two checks read other sites and can take over a minute. They use `check_timeout`
  (default 120 seconds), not `timeout`.
- On failure, `exc.code` carries the API's reason when it gives one (`invalid_url`,
  `unreachable`, `not_html`, `rate_limited`, `quota_exceeded`), `exc.retry_after` the
  seconds to wait and `exc.limit` the limit a 429 reached.

## Entity types

`detect` returns one of these in `type`, and masked text uses them as labels (`[EMAIL]`, `[TAX_ID_1]`):

| Type | What it covers |
| --- | --- |
| `PERSON`, `ORG`, `LOCATION`, `STREET`, `ZIP` | names, companies, places and addresses |
| `EMAIL`, `PHONE` | contact details |
| `IBAN`, `CREDIT_CARD` | bank account and card numbers, checksum verified |
| `IP_ADDRESS` | IPv4 and IPv6 addresses |
| `NATIONAL_ID` | identity and social insurance numbers: Spain, France, Belgium, Switzerland, Germany, Austria; German identity card and passport numbers; passport and driving licence numbers after their keyword |
| `TAX_ID` | German tax ID and tax number; German, Austrian, French and Swiss VAT numbers |
| `VEHICLE_ID` | vehicle identification numbers (VIN) |
| `DATE_OF_BIRTH` | a date next to "born", "geb.", "date de naissance", "fecha de nacimiento" and similar |
| `LICENSE_PLATE` | German and French licence plates; other formats after "Kennzeichen", "registration", "matrícula" |
| `CUSTOMER_ID` | customer, contract, member, policy, staff and patient numbers after their keyword |
| `CREDENTIAL` | passwords, PINs and user names after their keyword; API keys, tokens and private keys by shape |

New types may be added, so handle values you do not know. `betterprivacy.ENTITY_TYPES` holds the current list.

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
