"""Build a fixed-length UE3 Scaleform font package for the Android JPN locale.

The input is the original gfxfonts_jp_SF.xxx entry from the main expansion.
Use a local Simplified Chinese OTF or TTC, e.g. Noto Sans CJK SC (SIL OFL).
No game data or fonts are stored alongside this tool. macOS + Swift required.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import zlib

DEFAULT_FONT = '/Applications/MiniMax Design.app/Contents/Resources/app-resources/fonts/NotoSansCJKsc-Regular.otf'
SOURCE_SHA = '7a149fb604d2b9a1e151faafb20608f399c60b065f6e13c9186d6b20092e728f'
SWF = 5543
MAGIC = 0x9e2a83c1
GB = ''.join(bytes((a,b)).decode('gb2312', errors='ignore')
             for a in range(176,248) for b in range(161,255))


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _expand(raw):
    uo, size, co, csize = struct.unpack_from('<4I', raw, 133)
    magic, block, packed, unpacked = struct.unpack_from('<4I', raw, co)
    _check((uo, co, magic, block, size) == (5411, 1292, MAGIC, 131072, 4306740)
           and unpacked == size, 'Unexpected GFx package header')
    count = (size + block - 1) // block
    start = co + 16 + count*8
    _check(start + packed == co + csize <= len(raw), 'Invalid UE3 compressed size')
    payload = bytearray()
    for i in range(count):
        cs, us = struct.unpack_from('<II', raw, co+16+8*i)
        x = zlib.decompress(raw[start:start+cs])
        _check(len(x) == us, 'UE3 chunk size mismatch')
        payload += x
        start += cs
    _check(len(payload) == size and start == co+csize, 'Invalid UE3 chunk table')
    pos = SWF - uo
    _check(payload[pos:pos+4] == b'GFX\x0a', 'Missing GFx payload')
    length = struct.unpack_from('<I', payload, pos+4)[0]
    _check(length == len(payload)-pos-12, 'Unexpected GFx length')
    return payload, pos, length


def _pack(raw, payload):
    block = 131072
    chunks = [payload[i:i+block] for i in range(0,len(payload),block)]
    pieces = [zlib.compress(chunk, 9) for chunk in chunks]
    packed = b''.join(pieces)
    segment = (struct.pack('<4I', MAGIC, block, len(packed), len(payload))
               + b''.join(struct.pack('<II',len(c),len(p)) for c,p in zip(pieces,chunks))
               + packed)
    head = bytearray(raw[:1292])
    struct.pack_into('<I', head, 145, len(segment))
    return (bytes(head) + segment).ljust(len(raw), b'\0')


def _tags(swf):
    i = 12 + (5+4*(swf[8]>>3)+7)//8
    while i < len(swf):
        start = i
        word, = struct.unpack_from('<H', swf, i)
        i += 2
        tag, n = divmod(word,64)
        if n == 63:
            n, = struct.unpack_from('<I', swf, i)
            i += 4
        _check(i+n <= len(swf), 'Truncated GFx tag')
        yield tag, start, i, swf[i:i+n]
        i += n
        if tag == 0:
            _check(i == len(swf), 'Trailing GFx tags')
            return
    raise ValueError('Missing GFx end tag')


def _font(body):
    # DefineFont3, wide glyph offsets, 16-bit codepoints, layout metrics.
    _check(body[2] == 0x8c, 'Unexpected DefineFont3 flags')
    base = 7 + body[4]
    count, = struct.unpack_from('<H', body, base-2)
    offsets = struct.unpack_from('<%dI' % (count+1), body, base)
    codepos = base + offsets[-1]
    codes = struct.unpack_from('<%dH'%count, body, codepos)
    _check(offsets[0] == 4*(count+1) and sorted(codes) == list(codes),
           'Invalid GFx codes or offsets')
    layout = codepos + 2*count
    metrics = body[layout:layout+6]
    advance = struct.unpack_from('<%dh'%count, body, layout+6)
    boxpos = layout + 6 + 2*count
    entries = {}
    for i,cp in enumerate(codes):
        end = boxpos + (5 + 4*(body[boxpos]>>3) + 7)//8
        glyph = bytes(body[base+offsets[i]:base+offsets[i+1]])
        _check(len(glyph) >= 2, 'Invalid glyph')
        entries[cp] = (advance[i],glyph,bytes(body[boxpos:end]))
        boxpos = end
    _check(body[boxpos:] == b'\x00\x00', 'Unexpected kerning table')
    return bytes(body[:base-2]), bytes(metrics), entries


def _render(text, font_path):
    path = Path(font_path).expanduser().resolve(strict=True)
    with TemporaryDirectory(prefix='xcom-glyph-') as tmp:
        tool = str(Path(tmp) / 'glyphs')
        subprocess.run(['swiftc','-O',str(Path(__file__).with_name('Glyphs.swift')),
                        '-o',tool],check=True)
        data = subprocess.check_output([tool,str(path)], input=text.encode('utf8'))
    result = {}
    i = 0
    while i < len(data):
        cp, advance, n, m = struct.unpack_from('<4H',data,i)
        i += 8
        result[cp] = (advance,data[i:i+n],data[i+n:i+n+m])
        i += n + m
    _check(i == len(data), 'Truncated glyph stream')
    return result


def _encode(header, metrics, entries):
    codes = sorted(entries)
    n = len(codes)
    glyphs = bytearray()
    boxes = bytearray()
    offsets = [4*(n+1)]
    advance = []
    for code in codes:
        width,glyph,box = entries[code]
        offsets.append(offsets[-1]+len(glyph))
        glyphs += glyph
        boxes += box
        advance.append(width)
    return (header + struct.pack('<H',n) + struct.pack('<%dI'%(n+1),*offsets)
            + glyphs + struct.pack('<%dH'%n,*codes) + metrics
            + struct.pack('<%dh'%n,*advance) + boxes + b'\0\0')


def _replace(swf, fonts):
    # Keep all UE3 exports, the SWF length and binary-property sizes intact.
    # Existing XML metadata can carry harmless whitespace before its NUL.
    changes = []
    pad = 0
    for tag,start,pos,body in _tags(swf):
        if tag == 75:
            new = next(fonts)
            changes.append((start,pos+len(body),tag,new))
            pad += len(body)-len(new)
        elif tag == 77:
            _check(body.endswith(b'\0'),'Bad XML metadata')
            # A second pass may reuse the previous overlay's XML whitespace.
            xml = bytes(body[:-1]).rstrip(b' ')+b'\0'
            pad += len(body)-len(xml)
            changes.append((start,pos+len(body),tag,xml))
    if pad < 0:
        return None
    out = bytearray(swf)
    for start,end,tag,body in reversed(changes):
        if tag == 77:
            body = body[:-1] + b' '*pad + b'\0'
        out[start:end] = struct.pack('<HI',(tag<<6)|63,len(body)) + body
    _check(len(out) == len(swf), 'SWF length changed')
    return out


def coverage(raw):
    """Return characters with non-empty outlines shared by both UI fonts."""
    payload, pos, length = _expand(raw)
    fonts = [_font(b)[2] for t,_,_,b in _tags(payload[pos:pos+length]) if t == 75]
    _check(len(fonts) == 2, 'Expected two UI fonts')
    return set.intersection(*({chr(cp) for cp,(_,shape,_) in f.items() if len(shape)>2}
                              for f in fonts))


def patch_font(raw, text='', font_path=DEFAULT_FONT):
    """Preserve the JPN font names and Latin glyphs. Prioritize all translated text."""
    _check(hashlib.sha256(raw).hexdigest() == SOURCE_SHA,
           'Expected unmodified gfxfonts_jp_SF.xxx from Android v1.7.0')
    payload, pos, length = _expand(raw)
    swf = payload[pos:pos+length]
    styles = [_font(b) for t,_,_,b in _tags(swf) if t == 75]
    _check(len(styles) == 2, 'Wrong number of fonts')
    required = {c for c in text if c.isprintable() and not c.isspace()}
    _check(all(ord(c)<65536 for c in required), 'DefineFont3 supports BMP characters only')
    missing = {c for c in required if any(ord(c) not in style or
               len(style[ord(c)][1]) <= 2 for _,_,style in styles)}
    priority = ''.join(sorted(missing | {c for c in required if '\u3400'<=c<='\u9fff'}))
    order = ''.join(dict.fromkeys(priority + GB))
    replacement = _render(order, font_path)
    absent = missing - {chr(c) for c in replacement}
    _check(not absent,'Missing glyphs: ' + ''.join(sorted(absent)))
    # Keep kana, punctuation and Latin characters from both font variants.
    kept = [{cp:v for cp,v in style.items() if not 0x3400 <= cp <= 0x9fff}
            for _,_,style in styles]
    for limit in dict.fromkeys((len(order),5500,4800,4200,3755,len(priority))):
        selected = {ord(c):replacement[ord(c)] for c in order[:max(limit,len(priority))]
                    if ord(c) in replacement}
        fonts = (_encode(h,m,k | selected) for (h,m,_),k in zip(styles,kept))
        candidate = _replace(swf,fonts)
        if candidate is None:
            continue
        payload[pos:pos+length] = candidate
        out = _pack(raw,payload)
        if len(out) > len(raw):
            continue
        actual = coverage(out)
        _check(required <= actual,'Uncovered characters: '+''.join(sorted(required-actual)))
        return out
    raise ValueError('Font subset too large for the original package')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--font', default=DEFAULT_FONT)
    p.add_argument('--text', type=Path, help='UTF-8 translations to cover')
    a = p.parse_args()
    data = patch_font(a.input.read_bytes(),a.text.read_text('utf8') if a.text else '',a.font)
    with a.output.open('xb') as handle:
        handle.write(data)
    print('Bytes',len(data),'nonempty glyphs in both fonts',len(coverage(data)))

