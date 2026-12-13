"""Local-only menus in a disposable copy of main.17. Keep stock assets untouched."""
import hashlib
from struct import unpack_from, pack, pack_into
import zlib
from build import require

# Offsets, stored lengths and fingerprints of the exact packages in main.17.
PACKAGES = {
    'common': (592172557,1605423,'b350dea9758c8a9c6c148e3072af7ba5cd03eccbe7f43476387570c5d00be75a'),
    'mp': (594506760,195504,'83c9f50e491cfb6966239350c76301ef4bd790c896645a125f237d117b67b17a'),
    'shell': (594702264,1582211,'c53e4053b42df6c6424602a909dece653a70057766ca29b7e80ed522b924f147'),
    'strategy': (596284475,3246507,'8ea5ca276dd8b9af9983eb9ad04c7873138b18b6a910926cfe8f9643c2e6f918'),
    'tactical': (599530982,1387296,'ad194f33953220d2e850bae002afed2a6dad11646b42a76fe356d2b52344724c'),
    'game': (1032928195,2787501,'211ac99066f03764a5128518335ce85e3894e843806e2c5129134172247a8f91'),
    'uishell': (1037922990,279642,'231890909018227c54fcd3c5d85f1c11b8bf89d0f69a96619dd88a845708dcbf'),
}

# GFx PlaceObject2 records in the mission, recap and social screens.
# Do not instantiate login controls or share buttons. Replace each
# placement with an empty, terminated AS2 action of identical size. This keeps
# sprite frame counts, exports, neighboring controls and UE3 offsets stable.
PLACEMENTS = {
    'mp': {329485:'FacebookBtn'},
    'shell': {2349333:'FacebookBtn',2349366:'theGameCenter'},
    'strategy': {5153152:'FacebookBtn'},
    'tactical': {1191616:'FacebookBtn'},
}

def replace_controls(kind, source):
    b=bytearray(source)
    for at,name in PLACEMENTS.get(kind,{}).items():
        tag,length=unpack_from('<HI',b,at)
        end=at+6+length
        require(tag==26*64+63 and 5<length<64 and b[at+6:end].endswith(name.encode()+b'\0'),name)
        b[at:end]=pack('<HI',12*64+63,length)+bytes(length)
    if kind=='common':
        import advanced_ui
        start=2306613
        end=start+168595
        b[start:end]=advanced_ui.apply(bytes(b[start:end]))
    if kind=='shell':
        import shell_ui
        start=2820102
        size=unpack_from('<I',b,start+4)[0]
        require(b[start:start+3]==b'GFX' and 90000<size<105000,'Shell movie')
        b[start:start+size]=shell_ui.apply(bytes(b[start:start+size]))
    if kind in ('game','uishell'):
        import offline_cloud
        offline_cloud.apply(kind,b)
    require(len(b)==len(source),'unexpected new length '+kind)
    return bytes(b)

BLOCK=131072
MAGIC=0x9e2a83c1

def unpack_segment(d):
    tag,block,packed,size=unpack_from('<4I',d)
    count=(size+block-1)//block
    at=16+count*8
    require(tag==MAGIC and block==BLOCK and at+packed<=len(d),'UE3 header')
    out=bytearray()
    for i in range(count):
        cs,us=unpack_from('<II',d,16+i*8)
        part=zlib.decompress(d[at:at+cs])
        require(len(part)==us,'UE3 block')
        out+=part
        at+=cs
    require(at==16+8*count+packed and len(out)==size,'UE3 segment')
    return bytes(out)

def pack_segment(raw):
    pieces=[raw[i:i+BLOCK] for i in range(0,len(raw),BLOCK)]
    streams=[zlib.compress(x,9) for x in pieces]
    return (pack('<4I',MAGIC,BLOCK,sum(map(len,streams)),len(raw))+
            b''.join(pack('<II',len(c),len(u)) for c,u in zip(streams,pieces))+b''.join(streams))

def segments(data):
    if unpack_from('<I',data,4)[0]==BLOCK:
        return [(0,unpack_from('<I',data,12)[0],0,len(data))]
    count=unpack_from('<I',data,113)[0]
    require(0<count<=16,'unexpected segment count')
    return [unpack_from('<4I',data,117+16*i) for i in range(count)]

def expand(data):
    items=segments(data)
    out=bytearray(data[:items[0][0]])
    for uo,us,co,cs in items:
        part=unpack_segment(data[co:co+cs])
        require(len(out)==uo and us==len(part),'package table')
        out+=part
    return bytes(out)

def repack(source,modified):
    items=segments(source)
    out=bytearray(source[:items[0][2]])
    for i,(uo,us,co,cs) in enumerate(items):
        raw=modified[uo:uo+us]
        original=source[co:co+cs]
        compressed=original if unpack_segment(original)==raw else pack_segment(raw)
        if co:
            pack_into('<II',out,117+16*i+8,len(out),len(compressed))
        out+=compressed
    if len(out)>len(source):
        out=out[:items[0][2]]
        for i,(uo,us,co,cs) in enumerate(items):
            compressed=pack_segment(modified[uo:uo+us])
            if co: pack_into('<II',out,117+16*i+8,len(out),len(compressed))
            out+=compressed
    require(len(out)<=len(source),'offline data exceeds original size')
    out=bytes(out).ljust(len(source),b'\0')
    # The uncompressed prefix includes a portion of the physical chunk table.
    cut=items[0][0]
    require(expand(out)[cut:]==modified[cut:],'UE3 round trip')
    return out

def originals(main):
    with open(main,'rb') as f:
        for kind,(offset,size,digest) in PACKAGES.items():
            f.seek(offset)
            src=f.read(size)
            require(hashlib.sha256(src).hexdigest()==digest,'unexpected '+kind)
            yield kind,offset,src

def overlays(main):
    for kind,offset,src in originals(main):
        raw=expand(src)
        mod=replace_controls(kind,raw)
        if mod==raw: continue
        data=repack(src,mod)
        # Keep only the contiguous range that differs. No changes to the outer
        # OBB directory, package positions, section lengths or file sizes.
        left=next(i for i,(x,y) in enumerate(zip(src,data)) if x!=y)
        trim=next(i for i,(x,y) in enumerate(zip(reversed(src),reversed(data))) if x!=y)
        yield kind,offset+left,data[left:len(data)-trim]
