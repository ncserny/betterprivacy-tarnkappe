# BetterPrivacy for Kong Gateway

Attach the plugin to a dedicated OpenAI-compatible chat completions route.
Kong sends the ordered message contents to the BetterPrivacy guardrail before
proxying the request. The hosted service receives original text. A local
Tarnkappe instance can handle detection within your infrastructure.

Copy `handler.lua` and `schema.lua` into
`/usr/local/share/lua/5.1/kong/plugins/betterprivacy/` on each Kong node.
Add `betterprivacy` to `KONG_PLUGINS` (for example `bundled,betterprivacy`)
and restart Kong. Merge this into your declarative configuration with the
existing chat route name and a configured secret reference.

```yaml
plugins:
  - name: betterprivacy
    route: chat
    config:
      origin: https://api.betterprivacy.me
      api_key: "{vault://env/betterprivacy-api-key}"
      timeout_ms: 5000
```

Configure the environment vault and expose BETTERPRIVACY_API_KEY to Kong workers.
Use an HTTPS origin across network boundaries. The included test uses a disposable
local key on an isolated Compose network.

The plugin processes plain string content in user, assistant, developer and system
messages. Limit each request to 32 messages and 16 KiB of combined text. Only
`model`, `messages`, `stream`, `temperature`, `max_tokens` and `top_p` are accepted.
Keep model identifiers, headers, query strings and logs free of sensitive data.
Unsupported shapes and guardrail failures stop forwarding. Responses pass through
unchanged. Use the SDK for reversible masking.

From the repository root on Linux x86-64 run the integration test with Docker Compose v2.

```sh
docker build -t tarnkappe:local -f rust/Dockerfile .
bash integrations/kong/test.sh
```

## Installing a preview package

Download the .all.rock and SHA256SUMS from the [integration release](https://github.com/ncserny/betterprivacy-tarnkappe/releases/tag/integrations-v0.1.0).
Verify the package checksum and run `luarocks install ./kong-plugin-betterprivacy-0.1.0-1.all.rock` on each self-managed node using Kong's LuaRocks tree. This replaces the file copy step above. Configure the plugin and restart Kong as described above.
