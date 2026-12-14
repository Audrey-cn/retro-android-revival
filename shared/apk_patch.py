"""Reusable binary APK patching utilities for legacy Android game revival.

Provides:
- patch_arsc_utf8_string(): in-place UTF-8 string pool replacement in resources.arsc
  preserving chunk layout & offsets (for official app renaming).
- patch_manifest_axml(): binary AndroidManifest.xml patching that keeps <application>
  attributes strictly sorted by Android resourceId so PackageParser's binary search
  always resolves android:label (0x01010001) & android:icon (0x01010002) after
  injecting android:name (0x01010003).
- align_and_sign(): zipalign -p 4 + apksigner v2/v3 signing & verification.
"""
import hashlib
import shutil
import struct
import subprocess
from pathlib import Path


def patch_arsc_utf8_string(data: bytes, old_text: str, new_text: str) -> bytes:
    """In-place UTF-8 replacement inside resources.arsc without shifting any chunk offsets."""
    old_b = old_text.encode('utf-8')
    new_b = new_text.encode('utf-8')
    if len(new_b) > len(old_b):
        raise ValueError(f'new_text ({len(new_b)}B) must not exceed old_text ({len(old_b)}B)')
    out = bytearray(data)
    pos = out.find(old_b)
    if pos < 2:
        raise ValueError(f'Could not find {old_text!r} in resources.arsc')
    if out[pos - 2] != len(old_text) or out[pos - 1] != len(old_b):
        raise ValueError(f'Unexpected UTF-8 length prefix at {pos}: {out[pos-2:pos]}')
    out[pos - 2] = len(new_text)
    out[pos - 1] = len(new_b)
    out[pos:pos + len(new_b)] = new_b
    for i in range(len(new_b), len(old_b)):
        out[pos + i] = 0
    return bytes(out)


def patch_manifest_axml(
    data: bytes,
    app_class: str = None,
    old_version_name: str = None,
    new_version_name: str = None,
    new_version_code: int = None,
) -> bytes:
    """Patch binary AXML AndroidManifest.xml while preserving resourceId sort order."""
    buf = bytearray(data)
    sp_off = 8
    sp_type, sp_hdr_sz, sp_sz = struct.unpack_from('<HHI', buf, sp_off)
    assert sp_type == 0x0001, f'Expected StringPool chunk, got {hex(sp_type)}'
    str_cnt, _style_cnt, flags, strs_start, _styles_start = struct.unpack_from('<5I', buf, sp_off + 8)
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
        c_len = struct.unpack_from('<H', buf, p)[0]; p += 2
        return buf[p:p + c_len * 2].decode('utf-16-le')

    strings = [read_str(i) for i in range(str_cnt)]
    if old_version_name and new_version_name:
        for i, s in enumerate(strings):
            if s == old_version_name:
                strings[i] = new_version_name

    app_cls_idx = None
    if app_class:
        if app_class not in strings:
            strings.append(app_class)
        app_cls_idx = strings.index(app_class)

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
    new_sp = bytearray(struct.pack('<HHI5I', 0x0001, sp_hdr_sz, new_sp_sz,
                                   len(strings), 0, flags, new_strs_start, 0))
    for o in new_offsets:
        new_sp.extend(struct.pack('<I', o))
    new_sp.extend(pool)

    rest = bytearray(buf[sp_off + sp_sz:])
    ns_android_idx = strings.index('http://schemas.android.com/apk/res/android')
    app_tag_idx = strings.index('application')
    manifest_tag_idx = strings.index('manifest')
    res_ids = ()
    version_code_attr_idx = None
    name_attr_idx = None

    q = 0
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
        elif ctype == 0x0102:
            tag_name_idx = struct.unpack_from('<I', rest, q + 20)[0]
            attr_start, attr_sz, attr_cnt = struct.unpack_from('<HHH', rest, q + 24)
            if tag_name_idx == manifest_tag_idx and new_version_code is not None and version_code_attr_idx is not None:
                for ai in range(attr_cnt):
                    ap = q + 16 + attr_start + ai * attr_sz
                    if struct.unpack_from('<I', rest, ap + 4)[0] == version_code_attr_idx:
                        struct.pack_into('<I', rest, ap + 16, new_version_code)
            elif tag_name_idx == app_tag_idx and app_cls_idx is not None:
                if name_attr_idx is None:
                    raise ValueError('Missing android:name resource mapping')
                if attr_sz != 20:
                    raise ValueError(f'Unsupported AXML attribute size: {attr_sz}')

                # Replace existing android:name entries as a group. Keep other
                # namespaces (including unqualified "name") and their values.
                first = q + 16 + attr_start
                kept = []
                removed = set()
                insert_pos = None
                for ai in range(attr_cnt):
                    ap = first + ai * attr_sz
                    ns, name = struct.unpack_from('<II', rest, ap)
                    rid = res_ids[name] if name < len(res_ids) else 0xffffffff
                    if (ns < len(strings) and strings[ns] == strings[ns_android_idx]
                            and (rid == 0x01010003 or strings[name] == 'name')):
                        removed.add(ai)
                        continue
                    if insert_pos is None and rid > 0x01010003:
                        insert_pos = len(kept)
                    kept.append(rest[ap:ap + attr_sz])
                if insert_pos is None:
                    insert_pos = len(kept)
                kept.insert(insert_pos, struct.pack(
                    '<5I', ns_android_idx, name_attr_idx, app_cls_idx, 0x03000008, app_cls_idx))
                rest[first:first + attr_cnt * attr_sz] = b''.join(kept)
                csz += (len(kept) - attr_cnt) * attr_sz
                struct.pack_into('<I', rest, q + 4, csz)
                struct.pack_into('<H', rest, q + 28, len(kept))

                # idIndex, classIndex and styleIndex are one-based; zero means absent.
                for field in (q + 30, q + 32, q + 34):
                    old = struct.unpack_from('<H', rest, field)[0] - 1
                    if old < 0:
                        continue
                    pos = old - sum(i < old for i in removed)
                    pos = insert_pos if old in removed else pos + (pos >= insert_pos)
                    struct.pack_into('<H', rest, field, pos + 1)
        q += csz

    total_sz = 8 + len(new_sp) + len(rest)
    out = bytearray(struct.pack('<HHI', 0x0003, 8, total_sz))
    out.extend(new_sp)
    out.extend(rest)
    return bytes(out)


def align_and_sign(unsigned_apk: Path, output_apk: Path, keystore: Path, pass_file: Path) -> str:
    """Run zipalign -p 4, sign with apksigner v2/v3, verify, and return SHA-256."""
    aligned = unsigned_apk.with_suffix('.aligned.apk')
    signed = unsigned_apk.with_suffix('.signed.apk')
    subprocess.run(['zipalign', '-p', '-f', '4', str(unsigned_apk), str(aligned)], check=True)
    subprocess.run([
        'apksigner', 'sign',
        '--ks', str(keystore),
        '--ks-pass', 'file:' + str(pass_file),
        '--v4-signing-enabled', 'false',
        '--out', str(signed), str(aligned),
    ], check=True)
    subprocess.run(['zipalign', '-c', '-p', '4', str(signed)], check=True)
    subprocess.run(['apksigner', 'verify', '--verbose', '--print-certs', str(signed)], check=True)
    output_apk.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(signed, output_apk)
    return hashlib.sha256(output_apk.read_bytes()).hexdigest()
