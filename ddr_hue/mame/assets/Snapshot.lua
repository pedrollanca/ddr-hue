local view = os.getenv("DDR_HUE_VIEW")
if view then
    -- Saved per-game video settings take precedence over the command-line view.
    local target = manager.machine.render.targets[1]
    if target then
        for index, name in ipairs(target.view_names) do
            if name == view then
                target.view_index = index
                break
            end
        end
    end
end

local shared = os.getenv("DDR_INPUT_SCRIPT")
if shared then
    local ok, error = pcall(dofile, shared)
    if not ok then
        print("DDR-INPUT-ERROR\t" .. tostring(error))
        io.stdout:flush()
    end
end
-- The output manager in MAME 0.246/0.249 assigns contiguous IDs from 12345.
-- Continue from the first unused ID so outputs registered later are discovered too.
local next_id = 12345
local names = {}
local native = {}
local artwork = {}
local prefix = "ddr_hue_overlay:"
emu.register_frame_done(function()
    local output = manager.machine.output
    for i = next_id, next_id + 4095 do
        local name = output:id_to_name(i)
        if not name or name == "" then break end
        if name:sub(1, #prefix) == prefix then
            artwork[name] = name:sub(#prefix + 1)
        else
            names[#names + 1] = name
            native[name] = true
        end
        next_id = i + 1
    end
    -- Layouts create their named outputs before the game does. Only mirror
    -- real game outputs so artwork cannot mask a lamp fallback in DDR Hue.
    for item, source in pairs(artwork) do
        local value = native[source] and output:get_value(source) or 0
        if output:get_value(item) ~= value then
            output:set_value(item, value)
        end
    end
    local fields = {"DDR-OUTPUTS"}
    for _, name in ipairs(names) do
        local escaped = name:gsub(".", function(c) return string.format("%02x", c:byte()) end)
        fields[#fields + 1] = escaped .. "=" .. output:get_value(name)
    end
    io.stdout:write(table.concat(fields, "\t"), "\n")
    io.stdout:flush()
end)
