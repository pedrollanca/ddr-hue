import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from defusedxml.common import EntitiesForbidden

from ddr_hue import hue
from scripts.configure_badges import BEGIN, END, repository_slug, update_readme
from scripts.package_release import ROOT, VERSION, build_version, make_release, release_files


class PublishingTests(unittest.TestCase):
    def test_build_version_produces_stable_semver(self):
        self.assertEqual(build_version("0.1.0", 19), "0.1.19")
        self.assertEqual(build_version("1.0.0", 0), "1.0.0")
        for base, number in [("0.1", 3), ("1.0.3", 3), ("00.0.0", 3), ("1.0.0", -1)]:
            with self.assertRaises(ValueError):
                build_version(base, number)

    def test_zip_uses_tracked_application_files_and_embeds_version(self):
        tracked = [
            "README.md", "requirements.txt", "Start DDR Hue.cmd", "ddr_hue/__main__.py",
            "ddr_hue/mame/assets/CaptureInputs.lua", "ddr_hue/mame/assets/Snapshot.lua", VERSION,
            "ddr_hue/settings.json", "ddr_hue/__pycache__/cache.py", "pairing.json",
            "roms/game.zip", "tests/test_controller.py", ".git/config",
        ]
        self.assertEqual(set(release_files(tracked)), set(tracked[:7]))
        with TemporaryDirectory() as directory:
            archive, checksum = make_release(ROOT, Path(directory), "0.1.19", tracked)
            prefix = "DDR-Hue-v0.1.19-Windows/"
            with ZipFile(archive) as files:
                self.assertEqual(set(files.namelist()), {prefix + name for name in tracked[:7]})
                self.assertEqual(files.read(prefix + VERSION), b"0.1.19\n")
                self.assertIn(b"\r\n", files.read(prefix + "Start DDR Hue.cmd"))
            self.assertEqual(checksum.read_bytes(),
                             f"{hashlib.sha256(archive.read_bytes()).hexdigest()} *{archive.name}\n".encode("ascii"))
            first = archive.read_bytes()
            make_release(ROOT, Path(directory), "0.1.19", tracked)
            self.assertEqual(archive.read_bytes(), first)

    def test_badges_configure_from_git_url_without_replacing_other_readme_content(self):
        slug = repository_slug("git@github.com:example-owner/ddr-hue.git")
        self.assertEqual(slug, "example-owner/ddr-hue")
        original = f"# DDR Hue\n\n{BEGIN}\nPending\n{END}\n\nUsage"
        updated = update_readme(original, slug)
        self.assertIn("actions/workflows/build.yml/badge.svg?event=push", updated)
        self.assertIn("github.com/example-owner/ddr-hue/releases", updated)
        self.assertIn("](LICENSE)", updated)
        self.assertTrue(updated.endswith("\n\nUsage"))
        self.assertEqual(update_readme(updated, slug), updated)
        with self.assertRaises(ValueError):
            repository_slug("https://example.invalid/owner/repo")

    def test_pairing_import_rejects_xml_entities_before_decryption(self):
        with TemporaryDirectory() as directory:
            credentials = Path(directory) / "Pairing.xml"
            credentials.write_text(
                '<!DOCTYPE roots [<!ENTITY entity "not a credential">]><roots>&entity;</roots>',
                encoding="utf-8",
            )
            with self.assertRaises(EntitiesForbidden):
                hue.import_legacy("mame.exe", "127.0.0.1", credentials)
