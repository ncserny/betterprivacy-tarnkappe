"""Public production probes. No credentials, real inputs or response bodies in logs."""
import subprocess
import json
import sys
import time


def probe(path, expected, body=None):
    args = ["curl", "--silent", "--max-time", "10", "--max-filesize", "4096",
            "--write-out", "\n%{http_code}", "https://api.betterprivacy.me" + path]
    if body is not None:
        args.extend(["--json", body])
    raw = subprocess.check_output(args)
    payload, status = raw.rsplit(b"\n", 1)
    if int(status) != expected:
        raise RuntimeError(f"expected {expected}, received {int(status)}")
    if expected == 200 and json.loads(payload).get("status") != "ok":
        raise RuntimeError("unhealthy status")


def main():
    for path, expected, body in [
        ("/healthz", 200, None),
        ("/v1/usage", 401, None),
        ("/v1/pii/redact", 401, b'{"text":"demo@example.org"}'),
    ]:
        for attempt in range(3):
            try:
                probe(path, expected, body)
            except Exception as exc:
                print(path, str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
                if attempt == 2:
                    return 1
                time.sleep(5)
            else:
                print(path, expected)
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())
