"""Build official-named 'Beat Da Beat' (1.0.0) APK with neon edge-snap IL2CPP debug overlay."""
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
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
    buf = bytearray(data)
    # Chunk 0: XML header (8 bytes)
    # Chunk 1: StringPool (starts at offset 8)
    sp_off = 8
    sp_type, sp_hdr_sz, sp_sz = struct.unpack_from('<HHI', buf, sp_off)
    assert sp_type == 0x0001
    str_cnt, style_cnt, flags, strs_start, styles_start = struct.unpack_from('<5I', buf, sp_off + 8)
    is_utf8 = bool(flags & (1 << 8))
    offsets = list(struct.unpack_from(f'<{str_cnt}I', buf, sp_off + sp_hdr_sz))
    str_data_base = sp_off + strs_start

    def read_str(idx):
        p = str_data_base + offsets[idx]
        if is_utf8:
            c_len = buf[p]; p += 1
            if c_len & 0x80: c_len = ((c_len & 0x7f) << 8) | buf[p]; p += 1
            b_len = buf[p]; p += 1
            if b_len & 0x80: b_len = ((b_len & 0x7f) << 8) | buf[p]; p += 1
            return buf[p:p + b_len].decode('utf-8')
        else:
            c_len = struct.unpack_from('<H', buf, p)[0]; p += 2
            return buf[p:p + c_len * 2].decode('utf-16-le')

    strings = [read_str(i) for i in range(str_cnt)]
    # Update versionName string '0.1.11' -> '1.0.0' and append 'local.bdb.BdbApp' & 'name' if needed
    for i, s in enumerate(strings):
        if s == '0.1.11':
            strings[i] = '1.0.0'
    app_cls_idx = len(strings)
    strings.append('local.bdb.BdbApp')
    name_str_idx = strings.index('name') if 'name' in strings else None
    assert name_str_idx is not None, 'expected "name" in manifest string pool'

    # Rebuild StringPool (keep UTF-16LE or UTF-8 matching original flags)
    new_offsets = []
    pool = bytearray()
    for s in strings:
        new_offsets.append(len(pool))
        if is_utf8:
            b = s.encode('utf-8')
            assert len(s) < 128 and len(b) < 128
            pool.extend([len(s), len(b)])
            pool.extend(b)
            pool.append(0)
        else:
            b = s.encode('utf-16-le')
            pool.extend(struct.pack('<H', len(s)))
            pool.extend(b)
            pool.extend(b'\x00\x00')
    while len(pool) % 4:
        pool.append(0)

    new_strs_start = sp_hdr_sz + len(strings) * 4
    new_sp_sz = new_strs_start + len(pool)
    new_sp = bytearray()
    new_sp.extend(struct.pack('<HHI5I', 0x0001, sp_hdr_sz, new_sp_sz,
                              len(strings), 0, flags, new_strs_start, 0))
    for o in new_offsets:
        new_sp.extend(struct.pack('<I', o))
    new_sp.extend(pool)

    # Walk remaining chunks after original StringPool
    rest = bytearray(buf[sp_off + sp_sz:])
    # Find ResourceMap chunk (0x0180) and verify android:name (0x01010003) index
    q = 0
    ns_android_idx = strings.index('http://schemas.android.com/apk/res/android')
    app_tag_idx = strings.index('application')
    manifest_tag_idx = strings.index('manifest')
    version_code_attr_idx = None
    name_attr_idx = None

    while q < len(rest):
        ctype, chdr, csz = struct.unpack_from('<HHI', rest, q)
        if ctype == 0x0180:
            res_cnt = (csz - chdr) // 4
            res_ids = struct.unpack_from(f'<{res_cnt}I', rest, q + chdr)
            for idx, rid in enumerate(res_ids):
                if rid == 0x01010003:
                    name_attr_idx = idx
                elif rid == 0x0101021b:
                    version_code_attr_idx = idx
        elif ctype == 0x0102:  # START_ELEMENT
            tag_name_idx = struct.unpack_from('<I', rest, q + 20)[0]
            attr_start, attr_sz, attr_cnt = struct.unpack_from('<HHH', rest, q + 24)
            if tag_name_idx == manifest_tag_idx and version_code_attr_idx is not None:
                for ai in range(attr_cnt):
                    ap = q + 16 + attr_start + ai * attr_sz
                    a_name = struct.unpack_from('<I', rest, ap + 4)[0]
                    if a_name == version_code_attr_idx:
                        struct.pack_into('<I', rest, ap + 16, 13)
            elif tag_name_idx == app_tag_idx and name_attr_idx is not None:
                # Insert android:name (0x01010003) keeping attributes strictly sorted by resourceId
                # so Android PackageParser binary search finds android:label (0x01010001) & android:icon (0x01010002)!
                attr_entry = struct.pack('<IIIII', ns_android_idx, name_attr_idx, app_cls_idx, 0x03000008, app_cls_idx)
                insert_pos = attr_cnt
                for ai in range(attr_cnt):
                    ap = q + 16 + attr_start + ai * attr_sz
                    a_name = struct.unpack_from('<I', rest, ap + 4)[0]
                    a_rid = res_ids[a_name] if a_name < len(res_ids) else 0xffffffff
                    if a_rid > 0x01010003:
                        insert_pos = ai
                        break
                insert_at = q + 16 + attr_start + insert_pos * attr_sz
                rest[insert_at:insert_at] = attr_entry
                struct.pack_into('<I', rest, q + 4, csz + len(attr_entry))
                struct.pack_into('<H', rest, q + 28, attr_cnt + 1)
                csz += len(attr_entry)
        q += csz

    total_sz = 8 + len(new_sp) + len(rest)
    out = bytearray(struct.pack('<HHI', 0x0003, 8, total_sz))
    out.extend(new_sp)
    out.extend(rest)
    return bytes(out)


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
