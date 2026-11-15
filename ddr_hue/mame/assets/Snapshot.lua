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
local frame = 0
emu.register_frame_done(function()
    frame = frame + 1
    local output = manager.machine.output
    for i = next_id, next_id + 4095 do
        local name = output:id_to_name(i)
        if not name or name == "" then break end
        names[#names + 1] = name
        next_id = i + 1
    end
    local fields = {"DDR-OUTPUTS"}
    for _, name in ipairs(names) do
        local escaped = name:gsub(".", function(c) return string.format("%02x", c:byte()) end)
        fields[#fields + 1] = escaped .. "=" .. output:get_value(name)
    end
    io.stdout:write(table.concat(fields, "\t"), "\n")
    io.stdout:flush()
end)
