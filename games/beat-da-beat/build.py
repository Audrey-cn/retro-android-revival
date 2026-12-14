"""Build official-named 'Beat Da Beat' (1.0.0) APK with neon edge-snap IL2CPP debug overlay."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
# Support direct invocation from outside the repository root.
sys.path.insert(0, str(REPO / 'shared'))
from apk_patch import patch_manifest_axml

KEY_DIR = Path.home() / '.local/share/xcom-android17'


def run(*args):
    subprocess.run(list(map(str, args)), check=True)


def patch_arsc_app_name(data: bytes, old_name: str = 'Beat Da Beat Offline', new_name: str = 'Beat Da Beat') -> bytes:
    """In-place UTF-8 string pool replacement in resources.arsc preserving exact chunk layout."""
    old_b = old_name.encode('utf-8')
    new_b = new_name.encode('utf-8')
    assert len(new_b) <= len(old_b), 'new name must not exceed old name length'
    out = bytearray(data)
    pos = out.find(old_b)
    if pos < 2:
        raise ValueError(f'Could not find {old_name!r} in resources.arsc')
    # Android UTF-8 string pool entry format: [u8 utf16_len][u8 utf8_len][utf8 bytes][0x00]
    if out[pos - 2] != len(old_name) or out[pos - 1] != len(old_b):
        raise ValueError(f'Unexpected UTF-8 length prefix at {pos}: {out[pos-2:pos]}')
    out[pos - 2] = len(new_name)
    out[pos - 1] = len(new_b)
    out[pos:pos + len(new_b)] = new_b
    for i in range(len(new_b), len(old_b)):
        out[pos + i] = 0
    return bytes(out)


def patch_manifest(data: bytes) -> bytes:
    """Patch AXML AndroidManifest.xml:
    - android:versionCode -> 13
    - android:versionName -> '1.0.0'
    - <application>: inject android:name='local.bdb.BdbApp'
    """
    return patch_manifest_axml(
        data, app_class='local.bdb.BdbApp', old_version_name='0.1.11',
        new_version_name='1.0.0', new_version_code=13,
    )


def find_arm64_clang() -> Path:
    unity_ndk = Path('/Applications/Unity/Hub/Editor/6000.3.26f1/PlaybackEngines/AndroidPlayer/NDK')
    bins = sorted(unity_ndk.glob('toolchains/llvm/prebuilt/*/bin/aarch64-linux-android*-clang'))
    if not bins:
        raise FileNotFoundError('Could not locate ARM64 NDK clang')
    return bins[-1]


def build(source_apk: Path, output_apk: Path):
    sdk = Path(os.environ['ANDROID_HOME']) / 'platforms/android-36/android.jar'
    key = KEY_DIR / 'offline.p12'
    password = KEY_DIR / 'sign.pass'
    assert key.is_file() and password.is_file(), f'Missing signing key in {KEY_DIR}'

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 1. Compile ARM64 libbdbdebug.so
        clang = find_arm64_clang()
        debug_so = tmp / 'libbdbdebug.so'
        run(clang, '-shared', '-fPIC', '-O2', '-Wall', '-Wextra',
            ROOT / 'bdbdebug.c', '-o', debug_so, '-llog', '-ldl')

        # 2. Compile Java overlay -> classes2.dex
        classes = tmp / 'classes'
        classes.mkdir()
        run('javac', '--release', '8', '-encoding', 'UTF-8', '-cp', sdk, '-d', classes,
            ROOT / 'BdbUi.java', ROOT / 'BdbOverlay.java', ROOT / 'BdbApp.java')
        run('d8', '--min-api', '26', '--lib', sdk, '--output', tmp, *classes.rglob('*.class'))

        # 3. Repackage APK preserving uncompressed entries (resources.arsc, *.so)
        unsigned = tmp / 'unsigned.apk'
        aligned = tmp / 'aligned.apk'
        signed = tmp / 'signed.apk'
        with ZipFile(source_apk, 'r') as src, ZipFile(unsigned, 'w') as dst:
            for item in src.infolist():
                if item.filename.startswith('META-INF/'):
                    continue
                data = src.read(item.filename)
                if item.filename == 'AndroidManifest.xml':
                    data = patch_manifest(data)
                elif item.filename == 'resources.arsc':
                    data = patch_arsc_app_name(data, 'Beat Da Beat Offline', 'Beat Da Beat')
                zi = ZipInfo(item.filename)
                zi.compress_type = item.compress_type
                dst.writestr(zi, data)
            dst.write(tmp / 'classes.dex', 'classes2.dex', compress_type=8)
            zi_so = ZipInfo('lib/arm64-v8a/libbdbdebug.so')
            zi_so.compress_type = 0  # Stored uncompressed for 4KB page alignment
            dst.writestr(zi_so, debug_so.read_bytes())

        run('zipalign', '-p', '-f', '4', unsigned, aligned)
        run('apksigner', 'sign', '--ks', key, '--ks-pass', 'file:' + str(password),
            '--v4-signing-enabled', 'false', '--out', signed, aligned)
        run('zipalign', '-c', '-p', '4', signed)
        run('apksigner', 'verify', '--verbose', '--print-certs', signed)
        output_apk.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(signed, output_apk)
        print('APK SHA-256', hashlib.sha256(output_apk.read_bytes()).hexdigest())


if __name__ == '__main__':
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / 'data/source/beat-da-beat/Beat-Da-Beat-Offline-0.1.11.apk'
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else REPO / 'releases/Beat-Da-Beat-1.0.0.apk'
    build(src, out)
