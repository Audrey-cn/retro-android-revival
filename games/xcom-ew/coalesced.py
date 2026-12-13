"""Read and write a single XCOM: Enemy Within Android v17 Coalesced language resource.

A resource is a nested, ordered list of (path, sections), (section, pairs),
(key, text). Repeated names and empty values are significant. The game and
source OBB are always read-only. The decoder needs Python's cryptography
package and the matching engine from the user's local game.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
from zipfile import ZipFile

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_ENGINE = 'lib/armeabi-v7a/libUnrealEngine3.so'
_ENGINE_SHA = '75d09ede623124d882f1a9de0f9a54977f282a6a9a420be610ab3c2dbc7b74bb'
_LIMIT = 32 * 1024 * 1024
_I = struct.Struct('<i')


def _exact(f, n):
    data = f.read(n)
    if len(data) != n:
        raise ValueError('truncated resource or OBB directory')
    return data


def locate(obb_path, lang='INT'):
    """Return the byte offset and length of the selected resource in an OBB."""
    lang = lang.upper()
    if not re.fullmatch('[A-Z]{3}', lang):
        raise ValueError('expected a three letter language code')
    target = ('..\\XcomGame\\CookedAndroid\\Coalesced_' + lang + '.bin').encode()
    with Path(obb_path).open('rb') as f:
        if _exact(f, 7) != b'XComOBB':
            raise ValueError('not an XComOBB')
        count, = _I.unpack(_exact(f, 4))
        if not 0 < count <= 10000:
            raise ValueError('bad directory length')
        matches = []
        for i in range(count):
            n, = _I.unpack(_exact(f, 4))
            if not 0 < n <= 2048:
                raise ValueError('bad path length')
            name = _exact(f, n)
            if not name.endswith(b'\0'):
                raise ValueError('unterminated path')
            offset, length = struct.unpack('<QI', _exact(f, 12))
            if name[:-1].lower() == target.lower():
                matches.append((offset, length))
        if len(matches) != 1:
            raise ValueError(f'expected a single Coalesced_{lang}.bin')
        at, n = matches[0]
        if not (f.tell() <= at and 0 < n <= _LIMIT and n % 16 == 0
                and at + n <= os.fstat(f.fileno()).st_size):
            raise ValueError('invalid Coalesced extent')
        return at, n


def read_resource(obb_path, lang='INT'):
    at, n = locate(obb_path, lang)
    with Path(obb_path).open('rb') as f:
        f.seek(at)
        return _exact(f, n)


def _cipher(lib):
    if isinstance(lib, (bytes, bytearray)):
        code = lib
    elif Path(lib).suffix.lower() == '.apk':
        with ZipFile(lib) as z:
            if _ENGINE in z.namelist():
                code = z.read(_ENGINE)
            else:
                with ZipFile(io.BytesIO(z.read('assets/infoplay'))) as inner:
                    code = inner.read(_ENGINE)
    else:
        code = Path(lib).read_bytes()
    if hashlib.sha256(code).hexdigest() != _ENGINE_SHA:
        raise ValueError('expected the unmodified v17 ARMv7 engine')
    # appDecryptData's PC-relative address of the archive format constant.
    # Read from the user's matching engine, never store it in the script.
    at = 0xb0407c + struct.unpack_from('<I', code, 0xb040c4)[0]
    return Cipher(algorithms.AES(code[at:at + 32]), modes.ECB())


def decode(data, lib):
    if not (0 < len(data) <= _LIMIT and len(data) % 16 == 0):
        raise ValueError('bad Coalesced size')
    ctx = _cipher(lib).decryptor()
    f = io.BytesIO(ctx.update(data) + ctx.finalize())

    def count():
        n, = _I.unpack(_exact(f, 4))
        if not 0 <= n <= (len(data) - f.tell()) // 8:
            raise ValueError('bad element count')
        return n

    def string():
        n, = _I.unpack(_exact(f, 4))
        if n == 0:
            return ''
        # Every non-empty FString in this Android build uses UTF-16LE.
        if not 2 <= -n <= (len(data) - f.tell()) // 2:
            raise ValueError('bad UTF-16 length')
        raw = _exact(f, -n * 2)
        if not raw.endswith(b'\0\0'):
            raise ValueError('unterminated FString')
        return raw[:-2].decode('utf-16-le')

    result = []
    for _ in range(count()):
        path = string()
        sections = []
        for _ in range(count()):
            section = string()
            entries = [(string(), string()) for _ in range(count())]
            sections.append((section, entries))
        result.append((path, sections))
    if not result or any(f.read()):
        raise ValueError('empty resource or non-zero trailing bytes')
    return result


def encode(tree, lib, size=None):
    """Encode variable-length values. Optional size reserves the original OBB slot."""
    if not tree:
        raise ValueError('empty resource')
    out = bytearray(_I.pack(len(tree)))

    def string(text):
        if '\0' in text:
            raise ValueError('NUL inside FString')
        raw = text.encode('utf-16-le')
        out.extend(_I.pack(-(len(raw) // 2 + 1) if raw else 0))
        if raw:
            out.extend(raw)
            out.extend(b'\0\0')

    for path, sections in tree:
        string(path)
        out.extend(_I.pack(len(sections)))
        for section, entries in sections:
            string(section)
            out.extend(_I.pack(len(entries)))
            for key, value in entries:
                string(key)
                string(value)
    if size is None:
        size = (len(out) + 15) & ~15
    if not len(out) <= size <= _LIMIT or size % 16:
        raise ValueError(f'resource needs {len(out)} bytes, invalid slot size {size}')
    out.extend(bytes(size - len(out)))
    ctx = _cipher(lib).encryptor()
    return ctx.update(bytes(out)) + ctx.finalize()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'export', 'encode'])
    parser.add_argument('lib', type=Path, help='matching engine .so, game APK or full installer')
    parser.add_argument('source', type=Path, help='main OBB, resource .bin, or JSON for encode')
    parser.add_argument('output', type=Path, nargs='?', help='new JSON or .bin file')
    parser.add_argument('--lang', default='INT', help='OBB language code')
    parser.add_argument('--size', type=int, help='fixed output length when encoding')
    args = parser.parse_args()
    if args.action != 'check' and args.output is None:
        parser.error('export/encode require an output file')
    if args.action == 'encode':
        tree = json.loads(args.source.read_text(encoding='utf8'))
        data = encode(tree, args.lib, args.size)
        if json.loads(json.dumps(decode(data, args.lib))) != tree:
            raise ValueError('serialized data mismatch')
        with args.output.open('xb') as w:
            w.write(data)
    else:
        if args.source.suffix.lower() == '.obb':
            data = read_resource(args.source, args.lang)
        else:
            data = args.source.read_bytes()
        tree = decode(data, args.lib)
        if encode(tree, args.lib, len(data)) != data:
            raise ValueError('byte round-trip failed')
        if args.action == 'export':
            with args.output.open('x', encoding='utf8') as w:
                json.dump(tree, w, indent=1, ensure_ascii=False)
    print(len(tree), 'files,', sum(len(kv) for _, sections in tree for _, kv in sections),
          'values,', len(data), 'bytes, SHA-256', hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    os.umask(0o077)
    main()
