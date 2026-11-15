-- MAME's own switch poller emits exactly the tokens understood by this provider.
local directory = os.getenv("DDR_CAPTURE_DIR")
local machine = manager.machine
local input = machine.input
local poller = input:switch_code_poller()
local function hex(value)
    return (value:gsub(".", function(c) return string.format("%02x", c:byte()) end))
end

for number, device in pairs(input.device_classes.joystick.devices) do
    print("DDR-DEVICE\t" .. number .. "\t" .. hex(device.id) .. "\t" .. hex(device.name))
end

local active, remaining, frame, allow_skip = "", 0, 0, false
emu.register_frame_done(function()
    frame = frame + 1
    if frame == 1 then
        print("DDR-CAPTURE-READY")
        io.stdout:flush()
    end
    if frame % 6 == 0 then
        local command = io.open(directory .. "/request.txt", "r")
        if command then
            local id, label, skip = command:read("*l", "*l", "*l")
            command:close()
            os.remove(directory .. "/request.txt")
            if id and label then
                active, remaining, allow_skip = id, 960, skip == "1"
                poller:reset()
                machine:popmessage("Press " .. label .. (allow_skip and "  |  F8 to skip" or ""))
            end
        end
    end
    if remaining <= 0 then return end
    remaining = remaining - 1
    local code = poller:poll()
    local token = code and input:code_to_token(code)
    if token and (token:match("^JOYCODE_") or token:match("^KEYCODE_")) then
        local skipped = allow_skip and token == "KEYCODE_F8"
        print("DDR-CAPTURE\t" .. active .. "\t" .. (skipped and "SKIP" or token))
        io.stdout:flush()
        machine:popmessage(skipped and "Skipped" or "Captured " .. token)
        remaining = 0
    end
end)
