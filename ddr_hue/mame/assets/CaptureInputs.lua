-- Private MAME bootstrap for DDR Hue. No emulated game or ROM is loaded.
local directory = os.getenv("DDR_CAPTURE_DIR")
local input, poller
local frame, active, allow_skip = 0, "", false
local focused = false
local settle_until, candidate, pressed_since

local function write(message)
    print(message)
    io.stdout:flush()
end

local function hex(value)
    return (value:gsub(".", function(c) return string.format("%02x", c:byte()) end))
end

emu.register_start(function()
    local machine = manager.machine
    local ui = manager.ui
    if ui and ui.set_aggressive_input_focus then
        -- Windows gives native focus to the Tk dialog, which owns the attached frame.
        ui:set_aggressive_input_focus(true)
    end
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
        local regained_focus = gate and not focused
        focused = gate ~= nil
        local command = io.open(directory .. "/request.txt", "r")
        if command then
            local id, skip = command:read("*l", "*l")
            command:close()
            os.remove(directory .. "/request.txt")
            active, allow_skip = id or "", skip == "1"
        end
        if (command or regained_focus) and active ~= "" then
            -- Drain inputs already active while DirectInput settles after arming.
            poller:reset()
            settle_until = frame + 10
            candidate = nil
        end
    end
    if not focused or active == "" then return end
    local code = poller:poll()
    if frame <= settle_until then
        if frame == settle_until then write("DDR-CAPTURE-ARMED\t" .. active) end
        return
    end
    local token = code and input:code_to_token(code)
    if candidate and not input:code_pressed(candidate) then candidate = nil end
    if token and token:match("^JOYCODE_") and not candidate then
        candidate, pressed_since = code, frame
    end
    if not (token and token:match("^KEYCODE_")) then
        token = candidate and frame >= pressed_since + 2 and input:code_to_token(candidate)
    end
    if token and (token:match("^JOYCODE_") or token:match("^KEYCODE_")) then
        local skipped = allow_skip and token == "KEYCODE_F8"
        write("DDR-CAPTURE\t" .. active .. "\t" .. (skipped and "SKIP" or token))
        active = ""
    end
end)
