"""Add Chinese campaign text to both original English UI typefaces.

Build a second fixed-size font overlay. Use only one font overlay at a time.
No changes to game saves, text field sizes or the stock Western font library.
"""
from hashlib import sha256
from struct import unpack_from
from font import _check, _encode, _font, _tags, _expand, _replace, _pack

_START = 222626
_SIZE = 955510
_SHA = '1d7756b3cbc5fe69e9820d7c3f2cfee62e62bd9b9f88b7bd0e09e56bab7be489'
_FACES = {b'Alpha\0': (4705,b'AlphaSC\0'), b'AF Carplates Medium\0': (1115,b'AFSC\0')}


def select(tree):
    targets = {'FontLib':'gfxfonts_jp.fonts_jp','NormalFont':'AlphaSC,Normal',
               'TitleFont':'AFSC,Normal','ProtoFont':'AlphaSC,Normal'}
    for path, sections in tree:
        if path.endswith('GFxUI.int'):
            for _, fields in sections:
                for i,(k,v) in enumerate(fields):
                    if k in targets:
                        fields[i] = k,targets.pop(k)
    _check(not targets, 'Missing GFx typeface mapping')


def build(common, chinese):
    swf = bytes(common[_START:_START+_SIZE])
    _check(sha256(swf).hexdigest() == _SHA, 'English font library v17')
    payload, pos, length = _expand(chinese)
    target = payload[pos:pos+length]
    source = [_font(b) for t,_,_,b in _tags(target) if t==75]
    faces = []
    for tag, _, _, body in _tags(swf):
        if tag!=75 or body[5:5+body[4]] not in _FACES:
            continue
        pairs, name = _FACES[body[5:5+body[4]]]
        kern = body[-(2+6*pairs):]
        _check(unpack_from('<H', kern)[0]==pairs, 'Kerning table')
        h, metrics, original = _font(body[:-len(kern)]+bytes(2))
        header, _, mapping = source[len(faces)]
        _check(header[:2]==h[:2], 'Unexpected font ID')
        # Do not move the original English code points. Keep metrics, spacing
        # and all the existing kerning pairs when appending CJK glyphs.
        last = max(original)
        extra = {cp:g for cp,g in mapping.items() if cp>last}
        head = h[:4]+bytes([len(name)])+name
        font = _encode(head,metrics,original | extra)
        _check(_font(font)==(head,metrics,original | extra), 'English glyphs')
        faces.append(font[:-2]+kern)
    _check(len(faces)==2, 'Missing English typefaces')
    movie = _replace(target,iter(faces))
    _check(movie is not None,'Font overlay size')
    payload[pos:pos+length] = movie
    out = _pack(chinese,payload)
    _check(len(out)==len(chinese), 'English package size')
    staged, start, size = _expand(out)
    _check(staged[start:start+size]==movie,'English package round trip')
    return out
