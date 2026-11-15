# DDR Hue

DDR Hue is a Python/Tk Windows companion for MAME DDR and Dancing Stage. It previews cabinet outputs and uses Hue Entertainment to drive independently assigned light channels in one area.

## Source layout

- Start DDR Hue.cmd runs python -m ddr_hue with the local virtual environment if present. ddr_hue/ui/app.py owns the game picker, navigation, areas, channel assignment, and I/O lifecycle. UI dialogs, theme, and cabinet drawing live alongside it.
- ddr_hue/mame/core.py discovers ROM sets, launches a game, and parses MAME output. ddr_hue/mame/assets/Snapshot.lua reads the legacy output manager, including registered zero-valued lamps. Preserve TCP attach for separately launched MAME.
- ddr_hue/mame/shared_controls.py starts a hidden, ROM-free MAME process using its configured Windows input provider. ddr_hue/mame/assets/CaptureInputs.lua is its private boot script. Arm the poller only for the focused DDR Hue capture dialog. Save stable device IDs and normalized inputs. SharedInputs.lua applies saved bindings to the active title and runs against temporary MAME cfg copies so overrides stay out of the user's default files.
- ddr_hue/mame/cabinets.py resolves the cabinet layout from the current mix. ddr_hue/ui/cabinet_view.py distinguishes unreported signals from inactive lamps. ddr_hue/lighting_demo.py handles the ordered and manual tests.
- ddr_hue/settings.py saves preferences and renders per-light RGB. Prefer named lamp assignments and retain exact raw output options. ddr_hue/hue.py pins bridge HTTPS, caches area metadata by bridge, resolves current channel IDs at stream start, and uses the Hue Entertainment Python dependency for DTLS.
- Tests live in tests/. Keep test runs independent of existing user settings and credentials.

## Develop and test

Use Python 3.11+ with Tk. Install requirements.txt in a local .venv when testing Hue. Run python -m unittest discover -v and python -m ddr_hue --smoke-test. Record which MAME and Hue behaviors were tested on hardware.

The original Windows install uses MAME 0.249 in a folder named DDR MAME 246. Treat the D: repository and live installation as separate. Work on a feature branch from develop, verify changes before merging, and deploy to the live MAME installation when requested. main is the release baseline.

Settings, pairing data, and private controller profiles belong in the user's profile. Keep those files, bridge pins, MAME binaries, ROMs, disk images, and NVRAM out of Git. Update README.md when setup or source layout changes.
