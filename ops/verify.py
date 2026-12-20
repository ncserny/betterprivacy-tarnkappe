"""Five synthetic requests on a dedicated test account. Never print keys or responses."""
import argparse
import getpass
import http.client
import json
import os
import subprocess
import sys

from betterprivacy import BetterPrivacy

sample = {"text": "demo@example.org"}


def require(ok, label):
    if not ok:
        raise SystemExit(f"Failed: {label}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="loopback gateway fixture only")
    parser.add_argument("--revoked", action="store_true", help="expect 401 after revocation")
    args = parser.parse_args()
    base = "http://127.0.0.1:18182" if args.local else "https://api.betterprivacy.me"
    if args.local:
        key = os.environ["BP_LOCAL_TEST_KEY"]
    else:
        require(sys.stdin.isatty(), "use an interactive terminal")
        key = getpass.getpass("Disposable BetterPrivacy test key: ")
    require(key.startswith("bp_") and key.isascii() and key.isprintable(), "key format")

    def call(path, payload=None, guard=False, status=200):
        conn = (http.client.HTTPConnection("127.0.0.1", 18182, timeout=15)
                if args.local else http.client.HTTPSConnection("api.betterprivacy.me", timeout=15))
        headers = {"x-api-key": key} if guard else {"Authorization": "Bearer " + key}
        headers["Content-Type"] = "application/json"
        try:
            conn.request("GET" if payload is None else "POST", path,
                         None if payload is None else json.dumps(payload), headers)
            reply = conn.getresponse()
            require(reply.status == status, f"{path} returned HTTP {reply.status}, expected {status}")
            if status == 200:
                return json.loads(reply.read())
        finally:
            conn.close()

    if args.revoked:
        call("/v1/usage", status=401)
        call("/v1/pii/redact", sample, status=401)
        print("Revoked key rejected for usage and inference")
        return
    before = call("/v1/usage")["requests"]
    require(call("/v1/pii/redact", sample)["text"] == "[EMAIL]", "REST")
    client = BetterPrivacy(api_key=key, base_url=base)
    require(client.redact(sample["text"])["text"] == "[EMAIL]", "Python")
    script = """
import { BetterPrivacy } from '@betterprivacy/sdk';
import { readFileSync } from 'node:fs';
const apiKey = readFileSync(0, 'utf8');
const client = new BetterPrivacy({ apiKey, baseUrl: process.argv[1] });
if ((await client.redact('demo@example.org')).text !== '[EMAIL]') process.exit(1);
"""
    node = subprocess.run(["node", "--input-type=module", "-e", script, base],
                          input=key.encode(), capture_output=True, timeout=20)
    require(node.returncode == 0, "Node SDK (install @betterprivacy/sdk in the working directory)")
    rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "redact_pii", "arguments": sample}}
    require(call("/mcp", rpc)["result"]["structuredContent"]["text"] == "[EMAIL]", "MCP")
    guard = call("/beta/litellm_basic_guardrail_api",
                 {"texts": ["hello", "Email demo@example.org"]}, guard=True)
    require(guard["texts"] == ["hello", "Email [EMAIL]"], "gateway contract")
    require(call("/v1/usage")["requests"] == before + 5, "usage delta")
    print("REST, Python, Node, MCP, guardrail and +5 usage passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Check failed ({type(exc).__name__}). No automatic retries.")
