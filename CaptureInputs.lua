-- Private MAME bootstrap for DDR Hue. No emulated game or ROM is loaded.
local directory = os.getenv("DDR_CAPTURE_DIR")
local input, poller
local frame, active, allow_skip = 0, "", false
local focused = false

local function write(message)
    print(message)
    io.stdout:flush()
end

local function hex(value)
    return (value:gsub(".", function(c) return string.format("%02x", c:byte()) end))
end

emu.register_start(function()
    local machine = manager.machine
    input = machine.input
    poller = input:switch_code_poller()
    -- Stop background controller buttons from navigating the hidden system menu.
    local inactive = input:seq_from_tokens("NONE")
    for _, kind in pairs(machine.ioport.types) do
        if kind.token:match("^UI_") then
            machine.ioport:set_type_seq(kind, "standard", inactive)
        end
    end
    for number, device in pairs(input.device_classes.joystick.devices) do
        write("DDR-DEVICE\t" .. number .. "\t" .. hex(device.id) .. "\t" .. hex(device.name))
    end
    write("DDR-CAPTURE-READY")
end)

emu.register_frame_done(function()
    if not poller then return end
    frame = frame + 1
    if frame % 4 == 0 then
        local gate = io.open(directory .. "/focused.txt", "r")
        if gate then gate:close() end
        if gate and not focused then poller:reset() end
        focused = gate ~= nil
        local command = io.open(directory .. "/request.txt", "r")
        if command then
            local id, skip = command:read("*l", "*l")
            command:close()
            os.remove(directory .. "/request.txt")
            active, allow_skip = id or "", skip == "1"
            poller:reset()
        end
    end
    if not focused or active == "" then return end
    local code = poller:poll()
    local token = code and input:code_to_token(code)
    if token and (token:match("^JOYCODE_") or token:match("^KEYCODE_")) then
        local skipped = allow_skip and token == "KEYCODE_F8"
        write("DDR-CAPTURE\t" .. active .. "\t" .. (skipped and "SKIP" or token))
        active = ""
    end
end)
