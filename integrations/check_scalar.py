"""One synthetic batch through the production Scalar client. Never log credentials."""
import os
from playwright.sync_api import sync_playwright

origin = "https://api.betterprivacy.me"
endpoint = origin + "/v1/pii/batch"
token = os.environ.pop("BETTERPRIVACY_API_KEY")
assert token
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(service_workers="block")
    sent = []
    def route_request(route):
        req = route.request
        if req.method == "GET" and req.url.startswith(origin + "/"):
            return route.continue_()
        if req.url != endpoint or req.method != "POST" or sent:
            return route.abort()
        payload = req.post_data_json
        assert payload["texts"][0] == "Email demo@example.org"
        assert payload.get("mode", "redact") == "redact"
        sent.append(True)
        # Bind the credential only to the exact HTTPS destination and reject redirects.
        response = route.fetch(headers={**req.headers, "authorization": "Bearer " + token},
                               max_redirects=0)
        route.fulfill(response=response)
    page.route("**/*", route_request)
    page.goto(origin + "/docs")
    page.locator("button").filter(has_text="Test Request").first.click(timeout=20000)
    with page.expect_response(lambda r: r.url == endpoint, timeout=25000) as event:
        page.get_by_role("button", name="Send Request").last.click(timeout=10000)
    response = event.value
    print("Scalar batch HTTP", response.status)
    assert response.status == 200 and len(sent) == 1
    assert response.json()["texts"][0] == "Email [EMAIL]"
    page.get_by_text("Email [EMAIL]", exact=False).first.wait_for(state="visible", timeout=10000)
    print("Verified masked text in the Scalar response panel")
    browser.close()
