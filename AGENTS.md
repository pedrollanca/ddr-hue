# DDR Hue

DDR Hue is a Python/Tk Windows companion for MAME DDR and Dancing Stage. It previews cabinet outputs and uses Hue Entertainment to drive independently assigned light channels in one area.

## Code and behavior

- Start DDR Hue.cmd launches ddr_hue.py using the local virtual environment if present. ddr_hue.py owns the game picker, cabinet view, Hue setup, per-channel light assignments and I/O lifecycle.
- mame.py scans configured ROM directories, matches sets against MAME's catalog, launches a game, and parses MAME output. Snapshot.lua discovers registered names in legacy MAME, including zero-valued lamps. Preserve TCP attach for separately launched MAME.
- Match portable assignments by their cabinet role using the outputs actually present. Prefer explicit halogen and neon signals, with older System 573 fallbacks. Keep unknown outputs visible and selectable by exact name.
- controller_editor.py guides reusable input capture. CaptureInputs.lua uses MAME's own switch poller to get provider-specific tokens. shared_controls.py stores the stable device ID and normalized input. SharedInputs.lua matches connected devices and applies logical actions to the active title. Run shared profiles with temporary MAME cfg copies, because MAME saves runtime input overrides on exit.
- settings.py saves preferences and renders per-light RGB. Preserve the off/50%/100% marquee defaults and configurable neon modes. hue.py resolves channel membership at stream start, pins local bridge HTTPS, and uses the Hue Entertainment Python dependency for DTLS.
- cabinet_view.py draws Standard and Solo layouts and resolves Auto from the active mix. Keep unreported outputs visibly distinct from inactive lamps. ui_theme.py owns the shared dark palette. Persist Hue area metadata per bridge and refresh it in the background.

## Develop and test

Use Python 3.11+ with Tk. Install requirements.txt in a local .venv when testing Hue. Run python -m unittest discover -v and python ddr_hue.py --smoke-test. Hardware-free tests use synthetic values and must never touch pairing files. Record which MAME and Hue behaviors were tested on hardware.

The original Windows install uses MAME 0.249 in a folder named DDR MAME 246. Treat the D: repository and live installation as separate. Work on a feature branch from develop, verify changes before merging, and deploy to the live MAME installation when requested. main is the release baseline.

Settings and pairing data belong in the user's profile. Keep both files, legacy pairing material, private settings, MAME binaries, ROMs, disk images and NVRAM out of Git. Update README.md when public setup changes.
