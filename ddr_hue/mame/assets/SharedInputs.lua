-- Shared controller mapping. Loaded once by Snapshot.lua, after MAME reads its cfg.
local env = os.getenv("DDR_SHARED_INPUTS")
if not env then return end
local profiles = dofile(env)
local machine = manager.machine
local inputs = machine.input
local devices = inputs.device_classes.joystick.devices
local slots = {}

for number, device in pairs(devices) do
    local id = device.id:lower()
    -- Duplicate provider IDs cannot identify an individual device.
    if slots[id] == nil then slots[id] = number else slots[id] = false end
end

local selected, used_slots = {}, {}
for _, profile in ipairs(profiles) do
    local slot = profile.device == "" or slots[profile.device:lower()]
    if slot and not selected[profile.player] and not used_slots[slot] then
        selected[profile.player] = {slot=slot, profile=profile}
        if type(slot) == "number" then used_slots[slot] = true end
    end
end

local function action(field, token)
    if token:match("^START[12]$") then return tonumber(token:sub(-1)), "Start" end
    if token:match("^COIN[12]$") then return tonumber(token:sub(-1)), "Coin" end
    local player, kind = token:match("^P([12])_(.+)$")
    if not player then return end
    player = tonumber(player)
    -- Named fields cover Solo and other drivers with explicit cabinet labels.
    local name = field.name:lower()
    if name:find("up%-left") then return player, "Up-left" end
    if name:find("up%-right") then return player, "Up-right" end
    if name:match("select l") or name:match("menu left") then return player, "Select left" end
    if name:match("select r") or name:match("menu right") then return player, "Select right" end
    local directions = {JOYSTICK_UP="Up", JOYSTICK_DOWN="Down",
                        JOYSTICK_LEFT="Left", JOYSTICK_RIGHT="Right"}
    if directions[kind] then return player, directions[kind] end
    -- Standard System 573 DDR cabinet menu switches use JAMMA buttons 2 and 3.
    if kind == "BUTTON2" then return player, "Select left" end
    if kind == "BUTTON3" then return player, "Select right" end
end

local count = 0
for _, port in pairs(machine.ioport.ports) do
    for _, field in pairs(port.fields) do
        local token = machine.ioport:input_type_to_token(field.type, field.player)
        local player, name = action(field, token)
        local match = player and selected[player]
        local saved = match and match.profile.bindings[name]
        if saved then
            local codes = {}
            for code in saved:gmatch("[^\t]+") do
                if code:sub(1, 4) == "JOY:" and type(match.slot) == "number" then
                    code = "JOYCODE_" .. match.slot .. "_" .. code:sub(5)
                end
                if inputs:code_to_token(inputs:code_from_token(code)) == code then
                    codes[#codes + 1] = code
                end
            end
            if #codes > 0 then
                field:set_input_seq("standard", inputs:seq_from_tokens(table.concat(codes, " OR ")))
                count = count + 1
            end
        end
    end
end

print("DDR-INPUT-APPLIED\t" .. count)
io.stdout:flush()
