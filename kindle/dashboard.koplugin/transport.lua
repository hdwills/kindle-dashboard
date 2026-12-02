local socket = require("socket")
local https = require("ssl.https")
local M = {}

-- LuaSec calls socket.tcp() only while constructing its connection wrapper.
-- Use an IPv4 socket here: PW2 kernels may lack usable IPv6 even when DNS
-- returns AAAA records. Restore KOReader's factory before connecting/yielding.
function M.createIPv4()
    local original = socket.tcp
    local factory = https.tcp({})
    socket.tcp = function()
        local tcp, err = socket.tcp4()
        if not tcp then return nil, err end
        tcp:settimeout(10, "b")
        tcp:settimeout(30, "t")
        return tcp
    end
    local ok, connection = pcall(factory)
    socket.tcp = original
    if not ok then error(connection, 0) end
    return connection
end

return M
