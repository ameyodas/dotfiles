-- A small JSON reader (Hyprland's Lua has none built in). Enough for hypr/keybinds.json:
-- objects, arrays, strings (with \uXXXX escapes), numbers, true/false/null.
--   local json = require("modules.json")
--   local value, err = json.decode(text)

local M = {}

local escapes = { ['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b", f = "\f", n = "\n", r = "\r", t = "\t" }

local function utf8_char(cp)
    if cp < 0x80 then return string.char(cp) end
    if cp < 0x800 then return string.char(0xC0 | (cp >> 6), 0x80 | (cp & 0x3F)) end
    if cp < 0x10000 then
        return string.char(0xE0 | (cp >> 12), 0x80 | ((cp >> 6) & 0x3F), 0x80 | (cp & 0x3F))
    end
    return string.char(0xF0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3F), 0x80 | ((cp >> 6) & 0x3F), 0x80 | (cp & 0x3F))
end

function M.decode(s)
    local pos = 1

    local function fail(msg)
        local line = select(2, s:sub(1, pos):gsub("\n", "")) + 1
        error(string.format("line %d: %s", line, msg), 0)
    end
    local function skip()
        pos = s:find("[^ \t\r\n]", pos) or #s + 1
    end

    local value

    local function str()
        pos = pos + 1 -- opening quote
        local out = {}
        while true do
            local c = s:sub(pos, pos)
            if c == "" then fail("unterminated string") end
            if c == '"' then pos = pos + 1; break end
            if c == "\\" then
                local e = s:sub(pos + 1, pos + 1)
                if e == "u" then
                    local cp = tonumber(s:sub(pos + 2, pos + 5), 16) or fail("bad \\u escape")
                    pos = pos + 6
                    if cp >= 0xD800 and cp <= 0xDBFF and s:sub(pos, pos + 1) == "\\u" then -- surrogate pair
                        local lo = tonumber(s:sub(pos + 2, pos + 5), 16) or 0
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00)
                        pos = pos + 6
                    end
                    out[#out + 1] = utf8_char(cp)
                else
                    out[#out + 1] = escapes[e] or fail("bad escape \\" .. e)
                    pos = pos + 2
                end
            else
                local stop = s:find('["\\]', pos) or #s + 1
                out[#out + 1] = s:sub(pos, stop - 1)
                pos = stop
            end
        end
        return table.concat(out)
    end

    function value()
        skip()
        local c = s:sub(pos, pos)
        if c == "{" then
            pos = pos + 1
            local obj = {}
            skip()
            if s:sub(pos, pos) == "}" then pos = pos + 1; return obj end
            while true do
                skip()
                if s:sub(pos, pos) ~= '"' then fail("expected a key") end
                local k = str()
                skip()
                if s:sub(pos, pos) ~= ":" then fail("expected ':'") end
                pos = pos + 1
                obj[k] = value()
                skip()
                local d = s:sub(pos, pos)
                pos = pos + 1
                if d == "}" then return obj end
                if d ~= "," then fail("expected ',' or '}'") end
            end
        elseif c == "[" then
            pos = pos + 1
            local arr = {}
            skip()
            if s:sub(pos, pos) == "]" then pos = pos + 1; return arr end
            while true do
                arr[#arr + 1] = value()
                skip()
                local d = s:sub(pos, pos)
                pos = pos + 1
                if d == "]" then return arr end
                if d ~= "," then fail("expected ',' or ']'") end
            end
        elseif c == '"' then
            return str()
        elseif s:sub(pos, pos + 3) == "true" then
            pos = pos + 4; return true
        elseif s:sub(pos, pos + 4) == "false" then
            pos = pos + 5; return false
        elseif s:sub(pos, pos + 3) == "null" then
            pos = pos + 4; return nil
        else
            local num = s:match("^-?%d+%.?%d*[eE]?[-+]?%d*", pos)
            if not num or num == "" then fail("unexpected '" .. c .. "'") end
            pos = pos + #num
            return math.tointeger(tonumber(num)) or tonumber(num)
        end
    end

    local ok, result = pcall(function()
        local v = value()
        skip()
        if pos <= #s then fail("trailing text") end
        return v
    end)
    if ok then return result end
    return nil, result
end

return M
