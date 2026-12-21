"""Run only on disposable loopback services. Never export credentials or execution data."""
import json
import os
import secrets
import time
from pathlib import Path

import httpx

TEMPLATES = Path(__file__).parent / "templates"
N8N = "http://127.0.0.1:5678"
QDRANT = "http://127.0.0.1:6333"
COLLECTION = "/collections/redacted_documents"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def wait_for(client, url):
    for _ in range(120):
        try:
            if client.get(url).is_success:
                return
        except httpx.TransportError:
            pass
        time.sleep(1)
    raise RuntimeError("Local service unavailable")


def result(raw, node):
    # n8n 2.50.17 stores execution results as a flatted reference table.
    table = json.loads(raw)
    item = table[0]
    for key in ["resultData", "runData", node, 0, "data", "main", 0, 0, "json"]:
        item = table[int(item[key])]
    return {k: table[int(v)] if isinstance(v, str) else v for k, v in item.items()}


def run():
    bp, ai = (os.environ.get(k) for k in ("BETTERPRIVACY_API_KEY", "OPENAI_API_KEY"))
    require(bp and ai, "Configure both n8n-live environment secrets")
    c = httpx.Client(base_url=N8N + "/rest/", trust_env=False, timeout=60,
                     headers={"browser-id": "ci", "origin": N8N})
    q = httpx.Client(base_url=QDRANT, trust_env=False, timeout=30)
    wait_for(c, N8N + "/healthz/readiness")
    wait_for(q, "/readyz")

    def post(path, **body):
        return c.post(path, json=body).raise_for_status().json()["data"]

    settings = c.get("settings").raise_for_status().json()["data"]
    require(settings["userManagement"]["showSetupOnFirstLoad"], "Expected empty n8n")
    post("owner/setup", email="test@example.org", firstName="Template", lastName="Lab",
         password=secrets.token_urlsafe(24) + "aA3")
    require(q.get(COLLECTION).status_code == 404, "Expected empty Qdrant")
    q.put(COLLECTION, json={"vectors": {"size": 1536, "distance": "Cosine"}}).raise_for_status()
    credentials = {}
    for kind, data in [
        ("httpBearerAuth", {"token": bp}),
        ("openAiApi", {"apiKey": ai, "url": "https://api.openai.com/v1"}),
        ("qdrantApi", {"apiKey": "local", "qdrantUrl": QDRANT}),
    ]:
        saved = post("credentials", name="Synthetic " + kind, type=kind, data=data)
        credentials[kind] = {key: saved[key] for key in ("id", "name")}

    for name in ("email", "tickets", "documents"):
        print("Checking", name, flush=True)
        w = json.loads((TEMPLATES / (name + ".json")).read_text())
        for node in w["nodes"]:
            kind = node["type"].split(".")[-1]
            if kind == "httpRequest":
                require(node["parameters"]["url"] == "https://api.betterprivacy.me/v1/pii/redact",
                        "Unexpected API destination")
            auth = {"httpRequest": "httpBearerAuth", "lmChatOpenAi": "openAiApi",
                    "embeddingsOpenAi": "openAiApi", "vectorStoreQdrant": "qdrantApi"}.get(kind)
            if auth:
                node["credentials"] = {auth: credentials[auth]}
        w.pop("active")
        w["settings"]["saveManualExecutions"] = True
        workflow = post("workflows", **w)
        start = post("workflows/" + workflow["id"] + "/run",
                     triggerToStartFrom={"name": "Run sample"}, workflowData=workflow)
        for _ in range(180):
            time.sleep(1)
            execution = c.get("executions/" + str(start["executionId"])).raise_for_status().json()["data"]
            if execution["status"] not in ("new", "running"):
                break
        require(execution["status"] == "success", "Workflow did not complete")
        raw = execution["data"]
        clean = result(raw, "Keep only redacted text")["text"]
        require("[EMAIL]" in clean and "demo@example.org" not in clean, "Address was not masked")
        if name == "tickets":
            require(result(raw, "Billing queue") == {"queue": "billing"}, "Unexpected queue")
        elif name == "email":
            answer = result(raw, "Summarize email")["text"].lower()
            require("friday" in answer and "demo@example.org" not in answer, "Check summary")
        else:
            rows = q.post(COLLECTION + "/points/scroll", json={
                "limit": 2, "with_payload": True, "with_vector": True
            }).raise_for_status().json()["result"]["points"]
            require(len(rows) == 1 and len(rows[0]["vector"]) == 1536 and any(rows[0]["vector"]),
                    "Expected one nonempty vector")
            payload = json.dumps(rows[0]["payload"])
            require(clean in payload and "demo@example.org" not in payload, "Unexpected stored text")
        print(name, "passed", flush=True)


if __name__ == "__main__":
    run()
