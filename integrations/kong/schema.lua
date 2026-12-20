local typedefs = require "kong.db.schema.typedefs"

return {
  name = "betterprivacy",
  fields = {
    { consumer = typedefs.no_consumer },
    { protocols = typedefs.protocols_http },
    { config = {
      type = "record",
      fields = {
        { origin = { type = "string", required = true, default = "https://api.betterprivacy.me",
                     match = "^https?://[%w%.%-]+:?%d*$" } },
        { api_key = { type = "string", required = true, encrypted = true, referenceable = true } },
        { timeout_ms = { type = "integer", default = 5000, between = { 1, 60000 } } },
      }
    } },
  }
}
