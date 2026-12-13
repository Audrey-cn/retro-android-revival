"""Read-only XComOBB validator. Optional extraction never overwrites existing data."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
from zipfile import ZipFile
from tempfile import NamedTemporaryFile

from build import PKG, OBBS, require

def verify(stream, dest=None):
    h=hashlib.sha256()
    def read(n):
        b=stream.read(n)
        require(len(b)==n,'truncated file')
        h.update(b)
        if dest: dest.write(b)
        return b
    require(read(7)==b'XComOBB','wrong format')
    count,=struct.unpack('<I',read(4))
    require(count in (2203,1072),'unexpected number of files')
    index=[]
    for i in range(count):
        n,=struct.unpack('<I',read(4))
        require(0<n<=2048 and read(n)[-1]==0,'bad entry name')
        index.append(struct.unpack('<QI',read(12)))
    end=stream.tell()
    for offset,size in sorted(index):
        require(offset==end,'overlap or missing data')
        end+=size
    require(end in (1550852315,1871716766),'unexpected length')
    while stream.tell()<end:
        read(min(1024*1024,end-stream.tell()))
    require(not stream.read(1),'unexpected trailing data')
    return count,end,h.hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='original installer APK or directory of expanded OBBs')
    parser.add_argument('--extract',type=Path,help='save verified OBBs in this local directory')
    args=parser.parse_args()
    if args.extract:
        args.extract.mkdir(exist_ok=True,parents=True)
    def check(stream,name,expected):
        if not args.extract:
            result=verify(stream)
            require(result[-1]==expected,'SHA-256 mismatch '+name)
        else:
            with NamedTemporaryFile(dir=args.extract) as tmp:
                result=verify(stream,tmp)
                require(result[-1]==expected,'SHA-256 mismatch '+name)
                tmp.flush()
                os.link(tmp.name,args.extract/name)
        print(name,*result,flush=True)
    for kind,expected in OBBS.items():
        name=f'{kind}.17.{PKG}.obb'
        if args.source.is_dir():
            with (args.source/name).open('rb') as stream:
                check(stream,name,expected)
        else:
            with ZipFile(args.source) as apk,apk.open('assets/sdcard/Android/obb/'+PKG+'/'+name) as stream:
                check(stream,name,expected)
if __name__=='__main__':
    os.umask(0o077)
    main()
