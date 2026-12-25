# DDR Hue

DDR Hue is a Windows companion for Dance Dance Revolution and Dancing Stage in MAME. It previews arcade cabinet lights, maps those signals to Philips Hue Entertainment channels, and reuses controller profiles across compatible games.

<!-- STATUS BADGES START -->
[![CI, security and packaging](https://github.com/pedrollanca/ddr-hue/actions/workflows/build.yml/badge.svg?event=push)](https://github.com/pedrollanca/ddr-hue/actions/workflows/build.yml)
[![Latest Windows release](https://img.shields.io/github/v/release/pedrollanca/ddr-hue)](https://github.com/pedrollanca/ddr-hue/releases/latest)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
<!-- STATUS BADGES END -->

## Quick start

1. Clone the source repository or download and extract the Windows ZIP when a release is available. Use a writable folder.
2. Install [Python 3.11 or newer](https://www.python.org/downloads/windows/) with Tcl/Tk and pip. In Command Prompt, from the extracted or cloned folder, run:

   ~~~bat
   py -3 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ~~~

3. Double-click **Start DDR Hue.cmd**. In **Connections**, select your existing **mame.exe**. Select an installed mix and click **Launch MAME**. Use **Rescan games** in Connections after adding game files.

**Preview demo** lets you try the cabinet preview without MAME or Hue. A compatible MAME installation and your own game files are needed to play. A Hue Bridge and compatible lights are needed for physical output. Python and MAME are installed separately from the ZIP.

## MAME and cabinet preview

DDR Hue scans MAME's configured ROM folders and lists sets that match its DDR and Dancing Stage catalog. MAME checks the ROM and disk dependencies when it launches. In **Cabinet & tests**, select **Auto**, **Standard** (two four-panel stages), or **Solo** (one six-panel stage). The raw output list shows which signals the running mix actually provides. Some games expose fewer lamp outputs than the diagram shows.

Games launched by DDR Hue use a bundled Lua script to discover registered lamp outputs on compatible MAME builds. Dismiss any MAME startup screen to let the game begin sending lamp data. To attach to an independently launched instance, start it with **-output network** and configure its host in **Connections**. The local default is **127.0.0.1** on TCP port **8000**. Network attachment shows outputs as MAME sends them.

In the **MAME overlay** picker, choose **Woofer + marquee** or **Woofer + top neon**, then launch the game from DDR Hue. Both widescreen views center the 4:3 game and put woofer rings in the side space. The upper lights follow the selected cabinet outputs when the game provides them. **Off** uses the normal game view. Choose **Full cabinet (with pads)** to show the player stage arrows or **Full cabinet (no pads)** to show the cabinet lights and Start buttons alone.

## Controllers

1. Plug in a keyboard, joystick, or USB dance pad. Open **Controllers → Capture a controller**, choose **Standard** or **Solo**, and click **Start guided capture**.
2. Follow the prompts in DDR Hue. Capture uses MAME's input provider in the background with no game loaded and pauses when the dialog loses focus. Use **Skip input** or **F8** for bindings you want to leave at their defaults.
3. Save the profile for Player 1 or Player 2. **Auto-match controllers** selects saved profiles by the device IDs MAME reports. You can also choose a specific profile or **MAME defaults**.

Standard is the default. Solo adds two diagonals. Enable **Guide: also capture alternate directions** to bind each arrow to a second input, such as a face button alongside the D-pad. Either input can trigger the arrow. You can also inspect or edit each slot individually. Some input providers identify devices by slot, so changing USB ports, controller order, or providers can affect matching. [MAME device ID documentation](https://docs.mamedev.org/advanced/devicemap.html)

## Philips Hue

1. In the Hue app, create an **Entertainment area** with the lights you want to use.
2. In DDR Hue **Connections**, enter the bridge's local IPv4 address. Press the bridge's link button and click **Pair bridge**, then select the Entertainment area. DDR Hue restores the saved area on startup. Use **Refresh areas** after changing the area or its lights.
3. In **Hue mappings**, add an assignment for each channel. Choose its cabinet signals, colors, and brightness, then click **Start live Hue** beside **Launch MAME**. Streaming uses UDP port **2100**. Stop any other app already streaming to the area.

The **Marquee** preset gives off, half, and full brightness for zero, one, or two active lamps. The **Blend** preset combines woofer and top neon colors. Use named signals to adapt across compatible games or **Raw** to target an exact MAME output.

- **Preview demo** previews a repeating pattern.
- **Test Hue lights** runs the pattern once on your assigned lights and then releases the area.
- **Manual Hue test** lets you click cabinet lamps or check a Hue channel directly. **All off** clears the current test and **Stop manual test** releases the area.
- **Start live Hue** switches an active light test directly to the running game.

## Settings and portability

DDR Hue saves **settings.json** and **pairing.json** next to the launcher. To migrate, copy settings.json, update the MAME path, and pair the bridge on the new PC. Keep pairing.json private because it contains bridge credentials. Both files are ignored by Git and excluded from release ZIPs.

## Development

The app is in [ddr_hue](ddr_hue), with [UI code](ddr_hue/ui), [MAME integration and Lua assets](ddr_hue/mame), [release scripts](scripts), and [tests](tests) in separate folders.

From a source checkout with the virtual environment active:

~~~bat
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m ruff check ddr_hue scripts tests
python -m bandit -r ddr_hue scripts --severity-level medium --confidence-level medium
python -m pip_audit -r requirements.txt
python -m coverage run -m unittest discover -v
python -m coverage run --append -m ddr_hue --smoke-test
python -m coverage report
~~~

## Builds and releases

[GitHub Actions](.github/workflows/build.yml) runs Ruff, Bandit, a runtime dependency audit, Windows tests on Python 3.11 and 3.12, and an extracted ZIP smoke test. Checks run on pushes and pull requests, with a weekly run to catch newly disclosed vulnerabilities. The coverage check requires 50% combined statement and branch coverage. Coverage, security reports, and successful test builds are available as workflow artifacts.

Actionlint and zizmor check workflow changes. Gitleaks scans Git history for credentials, including Philips Hue Entertainment client keys. Dependency review blocks pull requests that introduce high-severity vulnerabilities. Dependabot checks Python dependencies and GitHub Actions for updates weekly.

To publish from the default branch, open **Actions → Checks and releases → Run workflow** and select **Publish a Windows release after all checks pass**. A successful push to **main** also publishes a release. Each release includes the tested Windows ZIP, a SHA-256 checksum, and a Markdown changelog generated from commits since the previous release tag. See [CHANGELOG.md](CHANGELOG.md) for project highlights.

The major and minor version come from [ddr_hue/VERSION](ddr_hue/VERSION), and the workflow run number becomes the patch version. For example, run **42** in the **0.1** series publishes **v0.1.42**.

- Build a local ZIP with **python scripts/package_release.py**. Add **--run-number 42** to reproduce a CI build's version.
- Check the application version with **python -m ddr_hue --version**.

## License

DDR Hue's source code and documentation are released under the [MIT License](LICENSE). MAME and the Python dependencies are distributed separately under their own licenses. Use your own game ROMs and CHDs.
