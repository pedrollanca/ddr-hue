# DDR Hue

DDR Hue is a Windows desktop controller for Dance Dance Revolution and Dancing Stage in MAME. It reads arcade lamp states, previews them in WinForms, and drives two Philips Hue Play bars independently in one Entertainment area.

## Entry points and code

- Start DDR Hue.cmd opens DDR-Hue.ps1 in Windows PowerShell 5.1 with STA enabled. DDR-Hue.ps1 owns the GUI, setup, game picker, connection states, and stream lifecycle.
- GameCatalog.ps1 reads MAME's configured ROM directories and matches local sets to MAME game titles. MameGame.cs launches the selected game with network output and Snapshot.lua.
- Snapshot.lua discovers registered legacy MAME output IDs and emits full snapshots, including zero-valued and newly registered outputs. MameFeed.cs decodes snapshots, handles TCP 8000 for separately launched MAME, and encodes HueStream frames.
- Mappings.ps1 converts signals to bar colors. Keep the default marquee behavior at 0%, 50%, and 100% for zero, one, or two halogen inputs. Preserve configurable neon colors, brightness and overlap behavior.
- Bridge.ps1 handles pinned HTTPS requests and resolves Hue services to area channels. HueDatagrams.cs is the existing OpenSSL DTLS transport for UDP 2100. Keep high-frequency updates on Hue Entertainment.
- Cabinet.lay is the existing System 573 cabinet layout used by the virtual preview.

## Develop and test

Open this folder in VS Code. Use 64-bit Windows PowerShell 5.1 for runtime verification. Run the hardware-free check from the repository root:

    powershell.exe -NoProfile -STA -ExecutionPolicy RemoteSigned -File .\DDR-Hue.ps1 -SmokeTest

On the original PC, append -TestGamePicker to also scan the known MAME installation and check picker selection and refresh. The existing game picker test assumes ddr3mk is installed. Smoke tests exercise startup, dialogs, demo, signal decoding and two-channel packet encoding. For changes to real connection behavior, document what was verified against MAME or a Hue Bridge and what still needs hardware verification.

The original PC installation is D:\DDR MAME 246. Its executable reports MAME 0.249. On ddr3mk, body left/right high/low and speaker are the observed legacy signals. The literal halogen and neon names are preferred when present. Keep all available raw output names visible, including unmapped outputs.

## Settings and deployment

- Keep the source repo independent of the live installation. The installed controller is in the DDR Hue subfolder of the MAME installation. Its sibling Litra Glow launcher is a separate integration.
- Use an Entertainment area for streaming. A regular Hue room can contain the same bars and is managed separately by Hue.
- Keep PC.json, Pairing.xml, prior Litra Glow credentials, bridge pins, private settings, MAME binaries, ROMs, CHDs, and NVRAM out of Git. Test with synthetic inputs where possible. Never paste or log API keys.
- Update README.md for user-facing setup or startup changes. Verify a development change here before copying it into the live MAME installation.
