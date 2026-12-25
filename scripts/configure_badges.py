"""Configure the README status badges once this checkout has a GitHub repository."""
import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEGIN = "<!-- STATUS BADGES START -->"
END = "<!-- STATUS BADGES END -->"


def repository_slug(value):
    name = value.strip().removesuffix("/").removesuffix(".git")
    name = re.sub(r"^(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)", "", name)
    if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", name) or name.split("/")[1] in {".", ".."}:
        raise ValueError("Use a GitHub repository URL or owner/repository.")
    return name


def update_readme(text, slug):
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(END) < text.index(BEGIN):
        raise ValueError("README.md is missing its status badge markers.")
    github = f"https://github.com/{slug}"
    badges = (
        f"[![CI, security and packaging]({github}/actions/workflows/build.yml/badge.svg?event=push)]"
        f"({github}/actions/workflows/build.yml)\n"
        f"[![Latest Windows release](https://img.shields.io/github/v/release/{slug})]({github}/releases/latest)\n"
        "[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)"
    )
    before = text.split(BEGIN, 1)[0]
    after = text.split(END, 1)[1]
    return f"{before}{BEGIN}\n{badges}\n{END}{after}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", help="GitHub URL or owner/repository. Default: the origin remote.")
    options = parser.parse_args()
    remote = options.repository
    if not remote:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True,
        )
        if result.returncode:
            parser.error("Set an origin remote or pass --repository owner/repository.")
        remote = result.stdout
    readme = ROOT / "README.md"
    readme.write_text(update_readme(readme.read_text(encoding="utf-8"), repository_slug(remote)), encoding="utf-8")


if __name__ == "__main__":
    main()
