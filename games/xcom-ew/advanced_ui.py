"""Two native XComButtons in the original UE3 mobile options movie."""
from hashlib import sha256
from struct import pack, unpack_from
from font import _tags, _check

SOURCE = '32f1d7023a2289103a4cd9ed03be32f34aa7c25e98b30279a4a65c5232113da9'


def short(tag, body):
    _check(len(body) < 63, 'GFx short header')
    return pack('<H', 64*tag+len(body))+body


def push(*values):
    data = bytearray()
    for value in values:
        if isinstance(value, bytes):
            data += value
        elif isinstance(value, bool):
            data += bytes((5, int(value)))
        elif isinstance(value, int):
            data += b'\x07'+pack('<i', value)
        else:
            data += b'\0'+value.encode('utf8')+b'\0'
    return b'\x96'+pack('<H', len(data))+data


def language_buttons():
    # In SetFacebookLogButton register 1 is the Options screen, 2 is the
    # localized name of the active language. Keep both choices in a fixed
    # order. Only the other language owns the switch event path.
    this, active = b'\x04\x01', b'\x04\x02'
    panel = push(this, 'optionsSocial')+b'\x4e'
    label = panel+push('FacebookLogText')+b'\x4e'
    cur = panel+push('Cur')+b'\x4e'
    other = push(this, 'facebookLogButton')+b'\x4e'

    def set_value(obj, name, value):
        return obj+push(name, value)+b'\x4f'

    def call(obj, method, *args):
        return push(*reversed(args), len(args))+obj+push(method)+b'\x52\x17'

    code = (set_value(label, '_visible', False)
            + set_value(cur, '_visible', False)
            + set_value(other, '_visible', False))
    return code


def apply(swf):
    _check(sha256(swf).hexdigest() == SOURCE, 'Unknown OptionsPCScreen movie')
    out = bytearray(swf)
    # Four short tag headers recover exactly the 16 bytes for the second
    # instance of character 16. No other timeline or action offset moves.
    label, button = swf[5144:5170], swf[5176:5204]
    cur = b'\x26\x04\0'+button[3:10]+b'Cur\0'
    sprite = (swf[5126:5138]+short(26, label)+short(26, button)
              + short(26, cur)+swf[5204:5208])
    block = (short(37, swf[5050:5102])+short(74, swf[5108:5120])
             + pack('<HI', 39*64+63, len(sprite))+sprite)
    _check(len(block) == 5208-5044 and len(sprite) == 90, 'SocialPanel layout')
    out[5044:5208] = block

    # The shipping movie never needs the authoring preview. Trade its
    # sample data for the additional SetFacebookLogButton instructions.
    code = language_buttons()
    old_size = unpack_from('<H', swf, 162876)[0]
    debug_size = 162794-161903 - (len(code)-old_size)
    _check(old_size == 22 and debug_size > 7, 'Options function sizes')
    empty = push(' '*(debug_size-6))+b'\x17'
    out[162876:162900] = pack('<H',len(code))+code
    out[161901:162794] = pack('<H',len(empty))+empty
    # In OnFacebookButtonReleased, replace `targetPath(r1) + '.tabButton'` (12 bytes @161490..161502)
    # with direct `PUSH c[30]='FacebookLogButton'` + `PUSH " "; POP` (12 bytes exact)
    # so tapping the Advanced tab opens our flat XCOM-styled panel in 1 tap (no nested click!).
    _check(swf[161490:161502] == b'\x96\x02\x00\x04\x01\x4b\x96\x02\x00\x08\x39\x47', 'OnFacebookButtonReleased targetPath')
    out[161490:161502] = b'\x96\x02\x00\x08\x1e\x96\x03\x00\x00\x20\x00\x17'
    _check(len(swf) == len(out) and out[162900:] == swf[162900:], 'AVM1 layout')
    def actions(movie):
        return [(o,len(b)) for t,o,_,b in _tags(movie) if t in (12,59)]
    _check(actions(swf)==actions(out), 'GFx action index')
    return bytes(out)
