# DDR Hue

DDR Hue is a Windows companion for MAME's Dance Dance Revolution and Dancing Stage games. Launch a local game, see the cabinet lamps change in real time, and route those signals to Philips Hue lights.

## Requirements

- Windows and [Python 3.11 or newer](https://www.python.org/downloads/windows/) with Tcl/Tk and pip. The standard Python installer includes both.
- An existing MAME installation with your own DDR or Dancing Stage game files. The local snapshot path is verified with MAME 0.249 and uses the legacy output manager also present in 0.246.
- For physical lights, a Hue Bridge and color-capable Hue lights on the local network. The app uses the [Hue Entertainment Python library](https://pypi.org/project/hue-entertainment/) for DTLS streaming.

The previous controller ran in PowerShell and used OpenSSL from Strawberry Perl. This version uses Python and obtains its streaming dependencies through pip. Demo and MAME preview can run with just Python and Tk.

## Install and launch

Download or clone this repository and open **Command Prompt** in its folder. Run:

~~~bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

Double-click **Start DDR Hue.cmd**. In **Setup**, browse to **mame.exe**. The app scans MAME's configured ROM folders for directories, ZIPs and 7z files matching its DDR or Dancing Stage catalog. Choose a version at the top and click **Launch MAME**. Use **Scan games** after adding files. MAME checks the ROM and disk dependencies when launching each game.

Use **Cabinet layout** to choose **Standard** (two four-panel stages), **Solo** (one six-panel stage), or **Auto** (follow the mix). The choice is saved. In the live view, an unavailable lamp stays dim if MAME publishes no output for it. **Demo** runs a repeating, one-step-per-second cabinet test with the current step shown above the preview. It checks each marquee lamp and then both, each neon lamp and then both, cabinet side lamps, start buttons, and directional panels in order. The diagram shows top and marquee lights above the monitor, body lights beside it, buttons and woofer below it, and the selected dance stage layout at floor level. The list shows raw output names and values, including signals without light assignments. The overlay option uses the existing cabinet artwork installed for the game.

For a standalone MAME process, start it with **-output network** and set **MAME network host** to that PC. The default is **127.0.0.1** on TCP 8000. TCP attach can only show signals MAME sends during the connection. On supported MAME builds, the app's own launcher uses a Lua script to discover registered lamps that are currently off.

## Capture a controller once

1. Plug in your joystick or USB dance pad and open **Controllers → Capture a controller**. Choose Standard or Solo and click **Start guided capture**. The capture dialog uses MAME's input detection in the background with no game loaded. If a mix is selected, capture uses its configured input provider.
2. Follow the large prompts in DDR Hue. Capture pauses if the dialog loses focus. Release each input between steps. Use **Skip input** or **F8** to skip a step. The sequence includes the arrows, optional Solo diagonals, Start, Select left/right and Coin. Use **Manual capture** to redo an individual binding later.
3. Save the profile with its cabinet player. The app switches to **Auto-match controllers**. When you launch a mix, it uses the saved profiles for connected device IDs, with one controller per player. If two matching profiles target the same player, the most recently edited matching joystick profile wins. Keyboard-only profiles are fallbacks. You can also explicitly choose a profile or **MAME defaults**. Earlier native profiles, if present, are labeled **(MAME config)**.

The same saved directional and menu bindings apply in compatible standard DDR and Dancing Stage sets. On Solo 2000, the diagonal bindings apply to the actual six-panel fields and do not override unrelated buttons in standard cabinets. Skipped or absent controls retain MAME's existing assignments. The shared profile loads the original game configuration into a temporary copy so overrides never leak into your default MAME config. Use **MAME defaults** to make permanent per-game configuration changes.

Device matching uses the ID reported by MAME's Windows input provider. Some providers report slots such as XInput Player 1, which can follow the slot instead of the physical unit. Recheck the profile when changing providers, USB ports, or devices if Windows changes the ID. Controller profiles are stored with the rest of your GUI preferences in settings.json.

[MAME input device ID documentation](https://docs.mamedev.org/advanced/devicemap.html)


## Set up Hue

1. In the Hue phone app, open **Settings → Entertainment areas** and add the lights to one area. A Hue room can contain the same lights.
2. In DDR Hue **Setup**, enter the bridge's local IPv4 address. For a new pairing, confirm the IP, press the physical bridge button and click **Pair bridge**. The app pins the certificate presented during pairing. If you used the old DDR controller on the same Windows account, use **Use previous DDR pairing** to reuse its existing credentials.
3. Choose the Entertainment area. The app restores your saved selection and channel list on startup, then checks the bridge in the background. Use **Refresh areas** after adding or moving lights in Hue. In **Lights**, click **Add light**, select a Hue channel, then choose a behavior and signal. Save and repeat for the other lights. Click **Start Hue** to open one Entertainment session over UDP 2100. Stop other streaming apps first. **Check lights** queries bridge-reported Zigbee status.

The first assignment starts with **Marquee** and warm white at off/50%/100%. The second starts with **Blend** and separate woofer and top neon colors. You can change each light's inputs, mode, color, brightness and label. Add a **Single** assignment for a button, dance panel, or other output. Each Hue channel can have one assignment. The area and Bridge determine the available channel count. A multi-zone light may expose several channels.

Use named signals such as **Marquee left** and **Woofer neon** across games. DDR Hue resolves them from the running game's outputs. It recognizes halogen 1 and can fall back to the left cabinet high/low pair on older System 573 games. It recognizes both neon woofer and speaker. Absent signals stay dark. For another signal, run the game once and choose one of its discovered **Raw:** outputs. Raw assignments follow the exact output name.

### Test your physical lights

With the Hue area selected and assignments saved, click **Test Hue lights** at the top of the window. It runs the same cabinet pattern once using your real assignments and colors, including any extra outputs you assigned. At the end it briefly lights each assigned Hue channel by itself in dim warm white so you can identify the physical fixture even if its mapped signal stayed dark. The test starts and ends with an all-off step, then releases the Entertainment area so the bridge can restore its normal lighting state. Click **Stop Hue test** at any time to exit early.

Click **Manual Hue test** on the **Cabinet** page to control the test yourself. Click any lamp in the diagram to toggle that MAME signal through your saved mappings. For a wiring check, click an assigned light in **Direct channel check** to override that light with dim warm white. Click it again to return it to the mapping. **All off** clears the test signals and direct checks. **Stop manual test** releases the Hue area.

## Settings and migration

Preferences are saved in **%LOCALAPPDATA%\DDR-Hue\settings.json**, including the MAME path, last game, network host, overlay, area, light assignments and discovered outputs. Hue pairing is stored separately in **pairing.json** in the same folder. Keep pairing.json private because it contains bridge credentials. Both files are ignored by Git.

To switch PCs, copy settings.json to keep your assignments, then update the MAME path, pair the bridge, and refresh areas to confirm the channels. The earlier PowerShell install has separate settings and can run independently.

## Development

- [ddr_hue/ui](ddr_hue/ui) contains the Tk windows, theme, cabinet preview, and controller editor.
- [ddr_hue/mame](ddr_hue/mame) contains game discovery, MAME launching, and controller setup. Its [assets](ddr_hue/mame/assets) folder contains Lua scripts and the MAME cabinet layout.
- [ddr_hue](ddr_hue) contains Hue transport, settings, and light test behavior.
- [tests](tests) contains the hardware-free checks.

Run the hardware-free checks from the repository folder:

~~~bat
.venv\Scripts\python.exe -m unittest discover -v
.venv\Scripts\python.exe -m ddr_hue --smoke-test
~~~

See [AGENTS.md](AGENTS.md) for file responsibilities and development workflow. The repository contains no MAME executable, ROMs, disk images or credentials. A distribution license has not been selected.
