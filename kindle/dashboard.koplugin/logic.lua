local M = {}

-- Fixed UTC+8: device timezone settings do not affect the Beijing schedule.
function M.nextUpdate(now)
    local day = math.floor((now + 28800) / 86400) * 86400 - 28800
    -- Beijing 06:10 / 12:10 / 18:10, followed by next day's 06:10.
    for _, offset in ipairs({22200, 43800, 65400, 108600}) do
        if day + offset > now then return day + offset end
    end
end

function M.validPNG(data)
    if type(data) ~= "string" or #data < 45 or #data > 2097152 then return false end
    if data:sub(1, 8) ~= "\137PNG\r\n\26\n" or data:sub(13, 16) ~= "IHDR" then return false end
    local function uint32(pos)
        local a,b,c,d = data:byte(pos,pos+3)
        return ((a*256+b)*256+c)*256+d
    end
    return uint32(17) == 758 and uint32(21) == 1024
        and data:sub(-12) == "\0\0\0\0IEND\174B\96\130"
end

return M
