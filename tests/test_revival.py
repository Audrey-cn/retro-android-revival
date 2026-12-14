"""Offline regression tests: synthetic AXML, synthetic traces and a fake adb."""
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHARED = runpy.run_path(str(ROOT / "shared/apk_patch.py"))["patch_manifest_axml"]
BEAT = runpy.run_path(str(ROOT / "games/beat-da-beat/build.py"))["patch_manifest"]
ANDROID = "http://schemas.android.com/apk/res/android"
NONE = 0xffffffff


def manifest(names, utf8=True, mapped=True):
    """A small manifest with label, icon, optional names and debuggable."""
    strings = ["label", "icon", "name", "debuggable", "versionCode", ANDROID,
               "manifest", "application", "OldApp", "0.1.11", "android"]
    offsets = []
    pool = bytearray()
    for s in strings:
        offsets.append(len(pool))
        pool += (bytes([len(s), len(s)]) + s.encode() + b"\0" if utf8 else
                 struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\0\0")
    pool += bytes(-len(pool) % 4)
    start = 28 + 4 * len(strings)
    xml = struct.pack("<HHI5I", 1, 28, start + len(pool), len(strings), 0,
                      256 if utf8 else 0, start, 0)
    xml += struct.pack(f"<{len(strings)}I", *offsets) + pool
    xml += struct.pack("<HHI5I", 0x180, 8, 28, 0x1010001, 0x1010002,
                       0x1010003 if mapped else 0, 0x101000f, 0x101021b)

    def node(kind, payload):
        return struct.pack("<HHIII", kind, 16, 16 + len(payload), 1, NONE) + payload

    def element(tag, attrs):
        return node(0x102, struct.pack("<II6H", NONE, tag, 20, 20, len(attrs),
                                      0, 0, 0) + b"".join(attrs))

    def attr(index, value):
        return struct.pack("<5I", 5, index, value, 0x03000008, value)

    xml += node(0x100, struct.pack("<II", 10, 5))
    xml += element(6, [struct.pack("<5I", 5, 4, NONE, 0x10000008, 1)])
    xml += element(7, [attr(0, 8), attr(1, 8)] + [attr(2, 8)] * names + [attr(3, 8)])
    xml += node(0x103, struct.pack("<II", NONE, 7))
    xml += node(0x103, struct.pack("<II", NONE, 6))
    xml += node(0x101, struct.pack("<II", 10, 5))
    return struct.pack("<HHI", 3, 8, len(xml) + 8) + xml


class ManifestTests(unittest.TestCase):
    def check_manifest(self, count):
        for patch, target in ((lambda b: SHARED(b, app_class="NewApp"), "NewApp"),
                              (BEAT, "local.bdb.BdbApp")):
            for utf8 in (False, True):
                with self.subTest(target=target, utf8=utf8):
                    out = patch(manifest(count, utf8))
                    self.assertEqual(struct.unpack_from("<I", out, 4)[0], len(out))
                    q = 8 + struct.unpack_from("<I", out, 12)[0]
                    # Resource map, namespace start, manifest start.
                    for _ in range(3):
                        q += struct.unpack_from("<I", out, q + 4)[0]
                    self.assertEqual(struct.unpack_from("<I", out, q + 4)[0], 36 + 4 * 20)
                    self.assertEqual(struct.unpack_from("<H", out, q + 28)[0], 4)
                    attrs = [struct.unpack_from("<5I", out, q + 36 + i * 20) for i in range(4)]
                    self.assertEqual([a[1] for a in attrs], [0, 1, 2, 3])
                    self.assertEqual(attrs[2], (5, 2, 11, 0x03000008, 11))
                    self.assertEqual([a[4] for a in attrs], [8, 8, 11, 8])
                    string_start = struct.unpack_from("<I", out, 28)[0]
                    offset = struct.unpack_from("<I", out, 36 + 11 * 4)[0]
                    encoded = target.encode("utf-8" if utf8 else "utf-16-le")
                    pos = 8 + string_start + offset + 2
                    self.assertEqual(out[pos:pos + len(encoded)], encoded)
                    self.assertEqual(patch(out), out)

    def test_insert_once(self):
        self.check_manifest(0)

    def test_replace_existing_name(self):
        self.check_manifest(1)

    def test_collapse_duplicate_names(self):
        self.check_manifest(2)

    def test_unqualified_name_and_special_indices_survive(self):
        data = bytearray(manifest(1))
        app = 8 + struct.unpack_from("<I", data, 12)[0] + 28 + 24 + 56
        # The name in this fixture is not in Android's namespace.
        struct.pack_into("<I", data, app + 36 + 2 * 20, NONE)
        struct.pack_into("<3H", data, app + 30, 1, 4, 0)
        result = BEAT(data)
        app = 8 + struct.unpack_from("<I", result, 12)[0] + 28 + 24 + 56
        self.assertEqual(struct.unpack_from("<4H", result, app + 28), (5, 1, 5, 0))
        self.assertEqual(struct.unpack_from("<3I", result, app + 36 + 2 * 20), (NONE, 2, 8))
        self.assertEqual(struct.unpack_from("<3I", result, app + 36 + 3 * 20), (5, 2, 11))
        self.assertEqual(BEAT(result), result)

    def test_beat_preserves_version_patch(self):
        data = BEAT(manifest(1))
        self.assertIn(b"1.0.0", data)
        self.assertNotIn(b"0.1.11", data)
        tag = 8 + struct.unpack_from("<I", data, 12)[0] + 28 + 24
        self.assertEqual(struct.unpack_from("<I", data, tag + 36 + 16)[0], 13)

    def test_missing_android_name_mapping(self):
        with self.assertRaisesRegex(ValueError, "android:name"):
            BEAT(manifest(0, mapped=False))


class ScriptTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.d = Path(td.name)

    def measure(self, trace):
        adb = self.d / "adb"
        adb.write_text("""#!/bin/sh
case "$3" in
  pull) cp "$TRACE" "$5";;
  shell) if [ "$4" = dumpsys ]; then printf 'voltage: 4000\\ntemperature: 250\\n'; fi;;
  *) exit 2;;
esac
""")
        adb.chmod(0o700)
        data = self.d / "test.trace"
        data.write_bytes(trace)
        env = dict(os.environ, PATH=f"{self.d}:{os.environ['PATH']}",
                   TRACE=str(data), TMPDIR=str(self.d))
        return subprocess.run([ROOT / "shared/perf/measure_power.sh", "10", "fake"],
                              capture_output=True, text=True, env=env, timeout=10)

    def test_no_current_samples(self):
        for data in (b"", bytes.fromhex("0a05 b20202 0801")):
            with self.subTest(trace=data):
                result = self.measure(data)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("No BatteryCounters", result.stderr)

    def test_zero_is_a_sample(self):
        result = self.measure(bytes.fromhex("0a05 b20202 1800"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Samples=1 | Avg=0.0 mA", result.stdout)

    def test_normal_current(self):
        result = self.measure(bytes.fromhex("0a07 b20204 18 a08d06"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Samples=1 | Avg=100.0 mA", result.stdout)
        self.assertIn("0.40 W", result.stdout)

    def test_missing_font_and_ndk_do_not_create_output(self):
        script = self.d / "rebuild.sh"
        shutil.copy2(ROOT / "games/xcom-ew/rebuild.sh", script)
        for filename in ("offline_java.py", "shell_ui.py", "offline_cloud.py", "Glyphs.swift"):
            (self.d / filename).touch()
        (self.d / "font.py").write_text(f"DEFAULT_FONT = {str(self.d / 'missing.otf')!r}")
        for binary in ("swiftc", "javac", "keytool", "d8", "dexdump", "zipalign", "apksigner", "aapt"):
            tool = self.d / binary
            tool.write_text("#!/bin/sh\nexit 2\n")
            tool.chmod(0o700)
        sdk = self.d / "SDK"
        jar = sdk / "platforms/android-36/android.jar"
        jar.parent.mkdir(parents=True)
        jar.touch()
        out = self.d / "output"
        env = dict(os.environ, ANDROID_HOME=str(sdk), PATH=f"{self.d}:{os.environ['PATH']}")
        result = subprocess.run([script, jar, out], capture_output=True, text=True, env=env, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(out.exists())
        self.assertIn("missing.otf", result.stderr)
        self.assertIn("armv7a-linux-androideabi21-clang", result.stderr)

    def test_rebuild_lists_missing_sources_before_creating_output(self):
        script = self.d / "rebuild.sh"
        shutil.copy2(ROOT / "games/xcom-ew/rebuild.sh", script)
        source = self.d / "synthetic"
        source.touch()
        out = self.d / "output"
        result = subprocess.run([script, source, out], capture_output=True, text=True,
                                env=dict(os.environ, ANDROID_HOME=str(self.d)), timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(out.exists())
        for name in ("offline_java.py", "shell_ui.py", "offline_cloud.py", "Glyphs.swift"):
            self.assertIn(name, result.stderr)


if __name__ == "__main__":
    unittest.main()
