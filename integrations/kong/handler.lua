local http = require "resty.http"
local json = require "cjson.safe"

local plugin = { PRIORITY = 800, VERSION = "0.1.0" }
local roles = { user = true, assistant = true, system = true, developer = true }
local fields = { model = "string", messages = "table", stream = "boolean",
                 temperature = "number", max_tokens = "number", top_p = "number" }

local function reject(status, message)
  return kong.response.exit(status, { message = message })
end

local function extract(body)
  if type(body) ~= "table" or type(body.model) ~= "string" or
     type(body.messages) ~= "table" or #body.messages < 1 or #body.messages > 32 then
    return
  end
  for key, value in pairs(body) do
    if fields[key] ~= type(value) then return end
  end
  local texts = {}
  local bytes = 0
  for index, message in pairs(body.messages) do
    if type(index) ~= "number" or type(message) ~= "table" or
       not roles[message.role] or type(message.content) ~= "string" then return end
    for key in pairs(message) do
      if key ~= "role" and key ~= "content" then return end
    end
    bytes = bytes + #message.content
    if bytes > 16384 then return end
    texts[index] = message.content
  end
  return texts
end

function plugin:access(conf)
  if kong.request.get_method() ~= "POST" or kong.request.get_header("content-encoding") then
    return reject(400, "Expected an uncompressed chat POST")
  end
  local body = kong.request.get_body("application/json", 65536)
  local texts = extract(body)
  if not texts then return reject(422, "Expected plain text chat messages") end

  local client = http.new()
  client:set_timeout(conf.timeout_ms)
  local response = client:request_uri(conf.origin .. "/beta/litellm_basic_guardrail_api", {
    method = "POST",
    headers = { ["Content-Type"] = "application/json", ["x-api-key"] = conf.api_key },
    body = json.encode({ texts = texts }),
    ssl_verify = true,
  })
  if not response or response.status ~= 200 then
    return reject(503, "Privacy check unavailable")
  end
  local result = json.decode(response.body)
  if type(result) ~= "table" then return reject(502, "Invalid privacy response") end
  if result.action == "BLOCKED" then return reject(422, "Unsupported message content") end
  if result.action == "GUARDRAIL_INTERVENED" then
    if type(result.texts) ~= "table" or #result.texts ~= #texts then
      return reject(502, "Invalid privacy response")
    end
    for index, message in ipairs(body.messages) do
      if type(result.texts[index]) ~= "string" then return reject(502, "Invalid privacy response") end
      message.content = result.texts[index]
    end
  elseif result.action ~= "NONE" then
    return reject(502, "Invalid privacy response")
  end
  kong.service.request.set_header("Content-Type", "application/json")
  kong.service.request.set_raw_body(json.encode(body))
end

return plugin
