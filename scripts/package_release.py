"""Build a versioned Windows source ZIP from the Git-tracked application files."""
import argparse
import hashlib
import re
import subprocess
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = "ddr_hue/VERSION"
ROOT_FILES = {"README.md", "CHANGELOG.md", "requirements.txt", "Start DDR Hue.cmd", "LICENSE", "LICENSE.md", "LICENSE.txt"}
ASSET_TYPES = {".py", ".lua", ".lay"}


def build_version(base, run_number):
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.0", base):
        raise ValueError("Set ddr_hue/VERSION to MAJOR.MINOR.0.")
    if run_number < 0:
        raise ValueError("The build number cannot be negative.")
    return f"{base.rsplit('.', 1)[0]}.{run_number}"


def release_files(tracked):
    return sorted({
        name for name in tracked
        if name in ROOT_FILES or name == VERSION or (
            name.startswith("ddr_hue/")
            and PurePosixPath(name).suffix in ASSET_TYPES
            and "__pycache__" not in PurePosixPath(name).parts
        )
    })


def make_release(root, output_dir, version, tracked):
    folder = f"DDR-Hue-v{version}-Windows"
    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / f"{folder}.zip"
    members = release_files(tracked)
    required = {"README.md", "requirements.txt", "Start DDR Hue.cmd", "ddr_hue/__main__.py",
                "ddr_hue/mame/assets/CaptureInputs.lua", "ddr_hue/mame/assets/Snapshot.lua", VERSION}
    if missing := required.difference(members):
        raise ValueError(f"Required release files are missing: {', '.join(sorted(missing))}")
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for name in members:
            source = root / name
            if source.is_symlink() or not source.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"Unsafe archive source: {name}")
            content = f"{version}\n".encode("ascii") if name == VERSION else source.read_bytes()
            if name.endswith(".cmd"):
                content = content.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            # Fixed metadata keeps rebuilds of the same source and version reproducible.
            member = ZipInfo(f"{folder}/{name}")
            member.external_attr = 0o100644 << 16
            bundle.writestr(member, content, compress_type=ZIP_DEFLATED, compresslevel=9)
    checksum = archive.with_suffix(".zip.sha256")
    checksum.write_text(f"{hashlib.sha256(archive.read_bytes()).hexdigest()} *{archive.name}\n",
                        encoding="ascii", newline="\n")
    return archive, checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-number", type=int, default=0)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--github-output", type=Path)
    options = parser.parse_args()
    version = build_version((ROOT / VERSION).read_text(encoding="ascii").strip(), options.run_number)
    tracked = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, text=True,
        encoding="utf-8",
    ).stdout.split("\0")
    archive, checksum = make_release(ROOT, options.output_dir, version, tracked)
    if options.github_output:
        with options.github_output.open("a", encoding="utf-8") as output:
            output.write(f"tag=v{version}\narchive={archive.name}\nchecksum={checksum.name}\n")
    print(archive)
    print(checksum)


if __name__ == "__main__":
    main()
