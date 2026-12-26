"""Integration checks using a real apk-tools v3 binary and temporary EC keys.

Run: APK_BIN=/path/to/apk python3 -m unittest discover -s tests -v
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/prepare-apk-pages.py"
APK_BIN = os.environ.get("APK_BIN", "")
CONFIG = """CONFIG_LIBC="glibc"
CONFIG_LIBC_USE_GLIBC=y
CONFIG_USE_APK=y
CONFIG_SIGNED_PACKAGES=y
CONFIG_PER_FEED_REPO=y
CONFIG_TARGET_x86_64=y
"""


@unittest.skipUnless(APK_BIN and Path(APK_BIN).is_file(), "Set APK_BIN to apk-tools v3")
class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        self.output = self.root / "site"
        self.keys = self.root / "keys"
        self.keys.mkdir()
        self.private = self.root / "private-key.pem"
        self.public = self.keys / "public-key.pem"
        self.keypair(self.private, self.public)
        host_bin = self.source / "staging_dir/host/bin"
        host_bin.mkdir(parents=True)
        apk = host_bin / "apk"
        apk.symlink_to(Path(APK_BIN).resolve())
        (self.source / ".config").write_text(CONFIG)
        self.feeds = self.source / "bin/packages/x86_64"
        for name in ("base", "packages", "luci"):
            feed = self.feeds / name
            feed.mkdir(parents=True)
            pkg = feed / f"test-{name}-1.0-r1.apk"
            subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "--sign", str(self.private),
                            "mkpkg", "--info", f"name:test-{name}", "--info", "version:1.0-r1",
                            "--info", "arch:x86_64", "--output", str(pkg)],
                           check=True, capture_output=True)
            subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "--sign", str(self.private),
                            "mkndx", "--output", str(feed / "packages.adb"), str(pkg)],
                           check=True, capture_output=True)
        target = self.source / "bin/targets/x86/64/packages"
        target.mkdir(parents=True)
        (target / "kernel.apk").write_bytes(b"must not be published")
        (self.feeds / "base/private-key.pem").write_bytes(self.private.read_bytes())

    def keypair(self, private, public):
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey",
                        "-noout", "-out", str(private)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out",
                        str(public)], check=True, capture_output=True)

    def publish(self, public=None):
        return subprocess.run([sys.executable, str(SCRIPT), "--source", str(self.source),
                               "--output", str(self.output), "--public-key", str(public or self.public),
                               "--site-url", "https://example.github.io/builder",
                               "--source-commit", "a" * 64, "--run-url", "https://example.org/run"],
                              text=True, capture_output=True)

    def assert_rejected(self):
        result = self.publish()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse((self.output / "index.html").exists())

    def test_signed_feeds(self):
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(list(self.output.rglob("*.apk"))), 3)
        self.assertEqual(len(list(self.output.rglob("packages.adb"))), 3)
        self.assertFalse(list(self.output.rglob("private-key.pem")))
        self.assertFalse((self.output / "targets").exists())
        urls = (self.output / "repositories.list").read_text()
        self.assertIn("# https://example.github.io/builder/packages/x86_64/base/packages.adb", urls)
        self.assertIn("https://example.github.io/builder/packages/x86_64/luci/packages.adb", urls)
        for path in self.output.rglob("packages.adb"):
            subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "verify", str(path)],
                           check=True, capture_output=True)
        for path in self.output.rglob("*.apk"):
            subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "verify", str(path)],
                           check=True, capture_output=True)

    def test_signed_git_snapshot_version(self):
        feed = self.feeds / "base"
        pkg = feed / "firewall4-2026.11.08~3722eadc-r1.apk"
        subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "--sign", str(self.private),
                        "mkpkg", "--info", "name:firewall4",
                        "--info", "version:2026.11.08~3722eadc-r1",
                        "--info", "arch:x86_64", "--output", str(pkg)],
                       check=True, capture_output=True)
        subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "--sign", str(self.private),
                        "mkndx", "--output", str(feed / "packages.adb"),
                        *map(str, sorted(feed.glob("*.apk")))],
                       check=True, capture_output=True)
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        published = self.output / "packages/x86_64/base" / pkg.name
        self.assertEqual(published.read_bytes(), pkg.read_bytes())
        for path in (published, published.parent / "packages.adb"):
            subprocess.run([APK_BIN, "--keys-dir", str(self.keys), "verify", str(path)],
                           check=True, capture_output=True)

    def test_tilde_in_feed_directory_refused(self):
        (self.feeds / "luci").rename(self.feeds / "luci~unsafe")
        self.assert_rejected()

    def test_unsafe_apk_filename_refused(self):
        pkg = self.feeds / "luci/test-luci-1.0-r1.apk"
        pkg.rename(pkg.with_name("test-luci-1.0%2fr1.apk"))
        self.assert_rejected()

    def test_musl_refused(self):
        (self.source / ".config").write_text(CONFIG.replace('CONFIG_LIBC="glibc"', 'CONFIG_LIBC="musl"'))
        self.assert_rejected()

    def test_missing_index(self):
        (self.feeds / "luci/packages.adb").unlink()
        self.assert_rejected()

    def test_wrong_signing_key(self):
        self.keypair(self.root / "wrong.pem", self.public)
        self.assert_rejected()

    def test_bad_apk(self):
        (self.feeds / "luci/test-luci-1.0-r1.apk").write_bytes(b"tampered")
        self.assert_rejected()

    def test_bad_index(self):
        (self.feeds / "luci/packages.adb").write_bytes(b"tampered")
        self.assert_rejected()

    def test_nonempty_site(self):
        self.output.mkdir()
        (self.output / "old.apk").write_bytes(b"old")
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()
