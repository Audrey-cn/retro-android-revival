"""Slim patch.17.com.tt2kgames.xcomew.obb (-1.21 GB unused GPU TFCs) and translate
all 717 SN*_SF_LOC_INT.xxx voice-subtitle packages into Simplified Chinese (UTF-16LE).

Verified on Redmi K90 Pro Max (Adreno 840):
  appGetAndroidTextureFormatName() == "_DXT"
  Keeping *_DXT.tfc (367.5 MB) and stripping *_ATITC.tfc (370.9 MB),
  *_ETC.tfc (577.6 MB), and *_PVRTC.tfc (259.5 MB) saves 1,208.0 MB.
"""
from pathlib import Path
import json
import struct
import zlib

KEEP_TFC_SUFFIX = "_dxt.tfc"
DROP_TFC_SUFFIXES = ("_atitc.tfc", "_etc.tfc", "_pvrtc.tfc")
BLOCK_SIZE = 0x20000
UPK_MAGIC = 0x9E2A83C1


def _read_names_and_exports(dec, name_count, name_off, exp_count, exp_off):
    names = []
    p = name_off
    for _ in range(name_count):
        slen, = struct.unpack_from("<i", dec, p)
        p += 4
        if slen > 0:
            s = dec[p:p + slen - 1].decode("latin1")
            p += slen
        elif slen < 0:
            s = dec[p:p + (-slen - 1) * 2].decode("utf-16le")
            p += (-slen) * 2
        else:
            s = ""
        p += 8
        names.append(s)

    exports = []
    p = exp_off
    for _ in range(exp_count):
        entry_pos = p
        cls_idx, sup_idx, out_idx, nm_idx, nm_num, arch = struct.unpack_from("<iiiiii", dec, p)
        p += 24
        p += 8  # objFlags (Q)
        ser_sz_pos = p
        ser_sz, ser_off, exp_flags, net_cnt = struct.unpack_from("<iiii", dec, p)
        p += 16 + net_cnt * 4 + 20
        exports.append([names[nm_idx], ser_off, ser_sz, ser_sz_pos])
    return names, exports


def _decompress_upk(raw):
    assert struct.unpack_from("<I", raw, 0)[0] == UPK_MAGIC
    o = 12
    flen, = struct.unpack_from("<i", raw, o)
    o += 4 + abs(flen)
    pkg_flags, name_count, name_off, exp_count, exp_off, imp_count, imp_off = struct.unpack_from("<7I", raw, o)
    if not (pkg_flags & 0x02000000):
        return bytearray(raw), False, None, (name_count, name_off, exp_count, exp_off)

    chunk_pos = raw.find(b"\xc1\x83\x2a\x9e\x00\x00\x02\x00", 64)
    assert chunk_pos > 0, "compressed chunk magic not found"
    # Locate the FCompressedChunk entry (uoff=name_off, usz, coff=chunk_pos, csz) in the header
    chunk_meta_pos = raw.find(struct.pack("<I", name_off), 64, chunk_pos)
    while chunk_meta_pos != -1:
        uoff, usz, coff, csz = struct.unpack_from("<IIII", raw, chunk_meta_pos)
        if uoff == name_off and coff == chunk_pos:
            break
        chunk_meta_pos = raw.find(struct.pack("<I", name_off), chunk_meta_pos + 1, chunk_pos)
    assert chunk_meta_pos != -1, "FCompressedChunk entry not found in UPK header"

    out = bytearray(raw[:name_off])
    cur = chunk_pos
    while cur < len(raw) and raw[cur:cur + 4] == b"\xc1\x83\x2a\x9e":
        mg, bsz, ctot, utot = struct.unpack_from("<IIII", raw, cur)
        nblocks = (utot + bsz - 1) // bsz
        binfo = [struct.unpack_from("<II", raw, cur + 16 + i * 8) for i in range(nblocks)]
        p = cur + 16 + nblocks * 8
        for cs, us in binfo:
            out.extend(zlib.decompress(raw[p:p + cs]))
            p += cs
        cur = p
    return out, True, (chunk_meta_pos, chunk_pos, raw[:chunk_pos]), (name_count, name_off, exp_count, exp_off)


def _recompress_upk(dec, name_off, comp_info):
    chunk_meta_pos, chunk_pos, orig_prefix = comp_info
    payload = bytes(dec[name_off:])
    blocks = []
    for i in range(0, len(payload), BLOCK_SIZE):
        blk = payload[i:i + BLOCK_SIZE]
        cblk = zlib.compress(blk, 6)
        blocks.append((cblk, len(blk)))
    ctot = sum(len(c) for c, _ in blocks)
    utot = len(payload)
    chunk = bytearray(struct.pack("<IIII", UPK_MAGIC, BLOCK_SIZE, ctot, utot))
    for cblk, us in blocks:
        chunk.extend(struct.pack("<II", len(cblk), us))
    for cblk, _ in blocks:
        chunk.extend(cblk)

    hdr = bytearray(orig_prefix)
    struct.pack_into("<IIII", hdr, chunk_meta_pos, name_off, utot, chunk_pos, len(chunk))
    return bytes(hdr) + bytes(chunk)


def _patch_str_props(buf: bytearray, target_idx: int, idx_str: int, translations: dict):
    """Patch matching StrProperty entries inside buf in-place; returns (delta_bytes, count)."""
    edits = []
    pos = 0
    while pos + 28 <= len(buf):
        nidx, nnum, tidx, tnum = struct.unpack_from("<iiii", buf, pos)
        if nnum == 0 and tnum == 0 and nidx == target_idx and tidx == idx_str:
            psz, ai, slen = struct.unpack_from("<iii", buf, pos + 16)
            if ai == 0 and 0 < psz < 4096:
                if slen > 0 and 4 + slen == psz:
                    en = buf[pos + 28:pos + 28 + slen - 1].decode("latin1")
                    if en in translations:
                        edits.append((pos, 24 + psz, translations[en]))
                    pos += 24 + psz
                    continue
                elif slen < 0 and 4 + (-slen) * 2 == psz:
                    en = buf[pos + 28:pos + 28 + (-slen - 1) * 2].decode("utf-16le")
                    if en in translations:
                        edits.append((pos, 24 + psz, translations[en]))
                    pos += 24 + psz
                    continue
        pos += 1
    if not edits:
        return 0, 0
    delta = 0
    for epos, old_total, zh in reversed(edits):
        encoded = zh.encode("utf-16le") + b"\x00\x00"
        new_slen = -(len(zh) + 1)
        new_psz = 4 + len(encoded)
        repl = struct.pack("<iiiiiii", target_idx, 0, idx_str, 0, new_psz, 0, new_slen) + encoded
        buf[epos:epos + old_total] = repl
        delta += len(repl) - old_total
    return delta, len(edits)


def _patch_subtitles_array(buf: bytearray, pat_sub: bytes, idx_txt: int, idx_str: int, translations: dict):
    """Patch every Subtitles ArrayProperty inside buf; returns (total_delta, total_count)."""
    total_delta = 0
    total_count = 0
    search_from = 0
    while True:
        sp = buf.find(pat_sub, search_from)
        if sp < 0 or sp + 24 > len(buf):
            break
        arr_sz, aidx = struct.unpack_from("<ii", buf, sp + 16)
        if aidx != 0 or arr_sz <= 0 or sp + 24 + arr_sz > len(buf):
            search_from = sp + 4
            continue
        sub_start = sp + 24
        sub_end = sub_start + arr_sz
        sub = bytearray(buf[sub_start:sub_end])
        delta, cnt = _patch_str_props(sub, idx_txt, idx_str, translations)
        if cnt > 0:
            struct.pack_into("<i", buf, sp + 16, arr_sz + delta)
            buf[sub_start:sub_end] = sub
            total_delta += delta
            total_count += cnt
        search_from = sub_start + arr_sz + delta
    return total_delta, total_count


def patch_subtitle_upk(raw, translations):
    """Replace English SpokenText, Subtitles.Text, AND LocalizedSubtitles[INT].Subtitles.Text
    with UTF-16LE Chinese in one SN*_SF_LOC_INT.xxx."""
    dec, is_comp, comp_info, (name_count, name_off, exp_count, exp_off) = _decompress_upk(raw)
    names, exports = _read_names_and_exports(dec, name_count, name_off, exp_count, exp_off)
    if "StrProperty" not in names:
        return raw, 0

    idx_str = names.index("StrProperty")
    idx_arr = names.index("ArrayProperty") if "ArrayProperty" in names else -1
    idx_sub = names.index("Subtitles") if "Subtitles" in names else -1
    idx_txt = names.index("Text") if "Text" in names else -1
    idx_spoken = names.index("SpokenText") if "SpokenText" in names else -1
    idx_loc = names.index("LocalizedSubtitles") if "LocalizedSubtitles" in names else -1

    pat_sub = struct.pack("<iiii", idx_sub, 0, idx_arr, 0) if (idx_sub >= 0 and idx_arr >= 0) else None
    pat_loc = struct.pack("<iiii", idx_loc, 0, idx_arr, 0) if (idx_loc >= 0 and idx_arr >= 0) else None

    indexed_exports = sorted(enumerate(exports), key=lambda x: x[1][1])
    total_replaced = 0
    new_chunks = {}

    for orig_idx, (ename, soff, ssz, sz_pos) in indexed_exports:
        chunk = bytearray(dec[soff:soff + ssz])
        cnt_exp = 0

        # 1. Patch LocalizedSubtitles ArrayProperty (and its nested Subtitles ArrayProperties)
        if pat_loc is not None and pat_sub is not None and idx_txt >= 0:
            lp = chunk.find(pat_loc)
            if lp >= 0 and lp + 24 <= len(chunk):
                loc_sz, aidx = struct.unpack_from("<ii", chunk, lp + 16)
                if aidx == 0 and loc_sz > 0 and lp + 24 + loc_sz <= len(chunk):
                    loc_buf = bytearray(chunk[lp + 24:lp + 24 + loc_sz])
                    d_loc, c_loc = _patch_subtitles_array(loc_buf, pat_sub, idx_txt, idx_str, translations)
                    if c_loc > 0:
                        struct.pack_into("<i", chunk, lp + 16, loc_sz + d_loc)
                        chunk[lp + 24:lp + 24 + loc_sz] = loc_buf
                        cnt_exp += c_loc

        # 2. Patch top-level Subtitles ArrayProperty (before LocalizedSubtitles)
        if pat_sub is not None and idx_txt >= 0:
            loc_pos = chunk.find(pat_loc) if pat_loc is not None else len(chunk)
            if loc_pos < 0:
                loc_pos = len(chunk)
            head = bytearray(chunk[:loc_pos])
            d_sub, c_sub = _patch_subtitles_array(head, pat_sub, idx_txt, idx_str, translations)
            if c_sub > 0:
                chunk[:loc_pos] = head
                cnt_exp += c_sub

        # 3. Patch top-level SpokenText StrProperty (before LocalizedSubtitles)
        if idx_spoken >= 0:
            loc_pos = chunk.find(pat_loc) if pat_loc is not None else len(chunk)
            if loc_pos < 0:
                loc_pos = len(chunk)
            head = bytearray(chunk[:loc_pos])
            d_sp, c_sp = _patch_str_props(head, idx_spoken, idx_str, translations)
            if c_sp > 0:
                chunk[:loc_pos] = head
                cnt_exp += c_sp

        total_replaced += cnt_exp
        new_chunks[orig_idx] = (soff, ssz, sz_pos, bytes(chunk))

    if total_replaced == 0:
        return raw, 0

    # Rebuild dec with updated export SerialSize and SerialOffset
    first_exp_off = indexed_exports[0][1][1]
    rebuilt = bytearray(dec[:first_exp_off])
    cur_off = first_exp_off
    for orig_idx, (ename, old_off, old_sz, sz_pos) in indexed_exports:
        # Preserve any inter-export padding if present
        if old_off > cur_off:
            rebuilt.extend(dec[cur_off:old_off])
            cur_off = old_off
        _, _, _, data = new_chunks[orig_idx]
        new_off = len(rebuilt)
        rebuilt.extend(data)
        struct.pack_into("<ii", rebuilt, sz_pos, len(data), new_off)
        cur_off = old_off + old_sz
    if cur_off < len(dec):
        rebuilt.extend(dec[cur_off:])

    if is_comp:
        return _recompress_upk(rebuilt, name_off, comp_info), total_replaced
    return bytes(rebuilt), total_replaced


def build_slim_patch_obb(src_obb: Path, dst_obb: Path, translations: dict):
    """Stream src_obb -> dst_obb, stripping non-DXT TFCs and translating SN*_SF_LOC_INT.xxx."""
    with open(src_obb, "rb") as f:
        assert f.read(7) == b"XComOBB"
        count, = struct.unpack("<I", f.read(4))
        entries = []
        for _ in range(count):
            nl, = struct.unpack("<I", f.read(4))
            raw_name = f.read(nl)
            name = raw_name[:-1].decode("utf-8", "replace")
            off, sz = struct.unpack("<QI", f.read(12))
            entries.append((raw_name, name, off, sz))

        kept = []
        dropped_bytes = 0
        translated_pkgs = 0
        translated_lines = 0
        patched_blobs = {}

        for raw_name, name, off, sz in entries:
            low = name.lower()
            if low.endswith(DROP_TFC_SUFFIXES):
                dropped_bytes += sz
                continue
            if "_sf_loc_int.xxx" in low and translations:
                f.seek(off)
                raw = f.read(sz)
                patched, n = patch_subtitle_upk(raw, translations)
                if n > 0:
                    translated_pkgs += 1
                    translated_lines += n
                    patched_blobs[name] = patched
                    kept.append((raw_name, name, off, len(patched)))
                    continue
            kept.append((raw_name, name, off, sz))

        # Compute header size for XComOBB
        header_sz = 7 + 4 + sum(4 + len(rn) + 12 for rn, _, _, _ in kept)
        cur_off = header_sz
        header = bytearray(b"XComOBB" + struct.pack("<I", len(kept)))
        for raw_name, name, old_off, new_sz in kept:
            header.extend(struct.pack("<I", len(raw_name)))
            header.extend(raw_name)
            header.extend(struct.pack("<QI", cur_off, new_sz))
            cur_off += new_sz

        dst_obb.parent.mkdir(parents=True, exist_ok=True)
        with open(dst_obb, "wb") as out:
            out.write(header)
            for raw_name, name, old_off, new_sz in kept:
                if name in patched_blobs:
                    out.write(patched_blobs[name])
                else:
                    f.seek(old_off)
                    rem = new_sz
                    while rem > 0:
                        buf = f.read(min(4 * 1024 * 1024, rem))
                        if not buf:
                            raise EOFError(f"truncated entry {name}")
                        out.write(buf)
                        rem -= len(buf)

    return {
        "src_size": src_obb.stat().st_size,
        "dst_size": dst_obb.stat().st_size,
        "dropped_tfc_mb": round(dropped_bytes / 1024 / 1024, 1),
        "kept_files": len(kept),
        "translated_pkgs": translated_pkgs,
        "translated_lines": translated_lines,
    }


if __name__ == "__main__":
    import sys
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    trans_json = Path(sys.argv[3])
    trans = json.loads(trans_json.read_text(encoding="utf-8"))
    res = build_slim_patch_obb(src, dst, trans)
    print(json.dumps(res, ensure_ascii=False, indent=2))
