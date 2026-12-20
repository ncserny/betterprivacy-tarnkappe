package = "kong-plugin-betterprivacy"
version = "0.1.0-1"
source = {
  url = "https://github.com/ncserny/betterprivacy-tarnkappe/archive/34c03d877ab1c232016cf3fe646a8b7259f58e92.tar.gz",
  dir = "betterprivacy-tarnkappe-34c03d877ab1c232016cf3fe646a8b7259f58e92",
}
description = {
  summary = "Redact plain-text chat messages before Kong forwards them",
  homepage = "https://betterprivacy.me/developers/integrations/kong",
  license = "Apache-2.0",
}
dependencies = { "lua >= 5.1, < 5.5" }
build = {
  type = "builtin",
  modules = {
    ["kong.plugins.betterprivacy.handler"] = "integrations/kong/handler.lua",
    ["kong.plugins.betterprivacy.schema"] = "integrations/kong/schema.lua",
  },
}
