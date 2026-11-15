# DDR Hue for Windows

## Start here

1. Extract the entire folder to a writable location. Keep the files together. Double-click **Start DDR Hue.cmd**.
2. On the **MAME** setup tab, select your existing mame.exe. The manual game short name is used if no DDR sets are detected. The defaults match the installation inspected here. Leave the network host at 127.0.0.1 when MAME runs on this PC. The overlay option selects the cabinet view if the game has that artwork installed.
3. In the Philips Hue app, open **Settings > Entertainment areas**, then create or edit a dedicated Entertainment area and put both Play bars in it. If you already made a room called DDR, you can use the same lights in a separate Entertainment area. You can start with a single-bar area and rerun discovery after adding the second.
4. In **Bridge**, enter the bridge's local IPv4 address from the Hue app. Select the compatible 64-bit Strawberry Perl OpenSSL folder. This PC already has it at C:\Strawberry\c\bin. On another PC, use a 64-bit Strawberry Perl installation whose c\bin contains openssl.exe, libssl-3-x64__.dll and libcrypto-3-x64__.dll. The transport also uses SSL_handle_events, available in OpenSSL 3.2 and later. OpenSSL 3.6.1 was found here. Confirm the IP belongs to your bridge before pairing. Setup pins the public key presented at that address, then uses that pin for subsequent requests. On the same PC and Windows account as the original DDR setup, click **Use previous DDR pairing** to validate and reuse the saved credentials and bridge pin from the Litra Glow folder beside mame.exe. A fresh pairing requires pressing the physical bridge button and clicking **Pair**.
5. In **Entertainment**, click **Refresh areas**, select the area, then assign the marquee and neon bars by name. Click **Save setup**. If you want the virtual preview only, save the MAME settings and skip the Hue tabs.
6. Close any currently running MAME first, then choose a game from **DDR version** and click **Launch MAME**. **Scan games** refreshes the list from MAME's configured ROM folders. The picker matches local sets to MAME's game catalog. MAME checks ROM and disk dependencies when launching. Click **Start Hue** when ready. Stop any other app streaming to the bridge first, including the legacy DDR Hue speaker controller. **Stop Hue** releases the area. **Demo** exercises the preview without opening a bridge session. **Check lights** requests each assigned bar's Zigbee connectivity from the bridge.

The new controller runs alongside the installation as a separate package. The original Litra Glow launcher remains available for USB lighting. Its default launch also starts the old one-bar Hue streamer. Close it before using the new launcher for MAME. For a manual attach from the Litra launcher, the old script must be invoked with -NoHue and MAME must be configured for network output at the applicable .ini level.

## Signals and brightness

**Bar 1** starts at 0%, 50%, and 100% for zero, one, and two active halogen inputs. Warm white is an adjustable RGB color. These are software levels. The perceived brightness and color depend on the bar and its color gamut.

**Bar 2** uses separate colors and levels for woofer and top. When both are on, Blend averages their RGB after scaling. Woofer priority and Top priority give the selected source precedence. Shared color uses the woofer color and brightness whenever either input is on.

Mappings prefer the literal halogen and neon names. The installed MAME 0.249 executable in the folder named DDR MAME 246 registers different names for ddr3mk. The default approximation maps each side's pair of body lights to one halogen input and uses speaker for neon woofer. The top neon stays dark if its source is absent. In Mappings, enter exact names from Received output. A plus sign combines multiple sources with OR. A semicolon introduces a fallback evaluated only when the previous group contains no known output. A blank mapping disables that input.

The cabinet preview reuses the existing layout's lamp positions. A dark indicator means the name is absent, muted blue means zero, and mint means nonzero. The Received output list shows the most recent values for every output discovered while connected, including outputs without Hue assignments. It is a live view rather than an event log.

## MAME attachment and Hue limits

Launch MAME passes -output network on the command line without editing mame.ini. This launch also reads local Lua snapshots of MAME's output manager, including zero-valued lamps and names registered after launch. The snapshot path uses the legacy MAME output ID range and was verified with the installed 0.249 binary. Launching from this app selects its input snapshot script in place of any autoboot script supplied by configuration. An independently launched MAME can be attached automatically through TCP 8000. Start it with -output network. TCP-only attach can only display names sent by MAME while the connection is open. If you edit an .ini for manual attachment, check per-game overrides as well. Use a trusted local network for remote attachment.

Entertainment uses the Bridge CLIP v2 API to open one area and a DTLS stream on UDP 2100 to address distinct channels. The app resolves current channel IDs from the assigned entertainment services each time it opens the stream. This controller expects the dedicated area to contain exactly the assigned one or two single-channel bars. Hue Sync or another active Entertainment client may hold the stream. There is no fast REST fallback. The GUI reports DTLS writes and, on request, bridge-reported Zigbee connectivity. Entertainment frames have no individual lamp acknowledgement. With no MAME signal, the app sends black while the stream stays open.

## Move to another PC

Copy or extract the app folder to a writable location on the other PC. Copy Mappings.json from the old app folder if you customized the mappings. The MAME path, bridge IP, bar assignments and OpenSSL location are saved per Windows account in %LOCALAPPDATA%\DDR-Hue\PC.json. Hue credentials in Pairing.xml are protected for that Windows login on that PC. Use Setup again to choose the MAME executable and OpenSSL folder, pair the bridge, and rediscover the area. No credentials are included in the package. MAME, game files, artwork for the in-game view and Strawberry Perl are installed separately.

## Verification

- Windows PowerShell 5.1 / WinForms startup, Setup and Mappings dialogs, Demo, snapshot parser, marquee levels, and two-channel HueStream frame encoding.
- Installed MAME 0.249 with ddr3mk and a workspace copy of NVRAM. The Lua discovery read the real registered cabinet names and captured a deliberately late-created test output. The stock network attachment path was not confirmed because this session denied direct loopback client socket access.
- The original one-bar integration log shows a successful DTLS session and speaker updates. The bridge HTTPS probe was unreachable from this session. Pairing, live area and channel discovery, physical two-bar output and its timing still need a hardware pass. A separate MAME 0.246 binary was unavailable.

Sources: [Philips Hue V2 developer guidance](https://developers.meethue.com/new-hue-api/), [Philips Hue Entertainment setup](https://www.philips-hue.com/en-us/explore-hue/blog/connect-hue-sync-with-netflix), [HueStream v2 protocol implementation](https://pkg.go.dev/github.com/cB-Sigma/hue/entertainment), [MAME output options](https://docs.mamedev.org/commandline/commandline-all.html), [current MAME System 573 driver](https://github.com/mamedev/mame/blob/master/src/mame/konami/ksys573.cpp).
