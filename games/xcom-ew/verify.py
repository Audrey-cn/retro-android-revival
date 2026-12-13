"""Check a finished local build against the unmodified installer and main OBB."""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
from io import BytesIO
from collections import Counter
import coalesced, copy, font, subprocess, sys, re, offline_assets, enhance
from build import INNER, require, manifest, dex, OBBS

def verify(source,apk,main):
    with ZipFile(source) as src:
        inner=src.read('assets/infoplay')
    require(sha256(inner).hexdigest()==INNER,'wrong input')
    with open(main,'rb') as stream:
        digest=sha256()
        for block in iter(lambda:stream.read(1<<20),b''):
            digest.update(block)
        require(digest.hexdigest()==OBBS['main'],'unexpected main OBB')
    count=Counter()
    changed=[]
    with ZipFile(BytesIO(inner)) as original, ZipFile(apk) as out:
        require(out.testzip() is None,'zip error')
        require(out.read('AndroidManifest.xml')==manifest(original.read('AndroidManifest.xml')),'manifest')
        require(out.read('classes.dex')==dex(original.read('classes.dex')),'runtime')
        require(out.read('assets/obb.json')==original.read('assets/obb.json').replace(b'android/obb/',b'Android/obb/'),'OBB paths')
        require(len(set(out.namelist()))==len(out.namelist()),'duplicate paths')
        for path in original.namelist():
            if path.startswith(('META-INF/','.idea/')) or path in ('classes.dex','AndroidManifest.xml','assets/obb.json'):
                continue
            expected=original.read(path)
            if path==enhance.ENGINE_PATH: expected=enhance.patch_engine(expected)
            require(expected==out.read(path),path)
        cfg=dict(line.split('=',1) for line in out.read('assets/local/config.properties').decode('ascii').splitlines())
        both=cfg['both'].split(',')
        require(both==list(offline_assets.PACKAGES),'missing shared overlays')
        ranges=[]
        fps_parts=[f'{p}_{fps}' for fps in enhance.FPS_PROFILES for p in ('strings','english')]
        for part in ['font','latin']+fps_parts+both:
            data=out.read('assets/local/'+part+'.bin')
            require(str(len(data))==cfg[part+'.size'] and sha256(data).hexdigest()==cfg[part+'.sha'],part)
            start=int(cfg[part+'.offset'])
            if part in fps_parts and part!='strings_60':
                require(start==int(cfg['strings_60.offset']) and len(data)==int(cfg['strings_60.size']),part+' range')
            elif part=='latin':
                require(start==int(cfg['font.offset']) and len(data)==int(cfg['font.size']),'Latin range')
            else: ranges.append((start,start+len(data)))
        for left,right in zip(sorted(ranges),sorted(ranges)[1:]):
            require(left[1]<=right[0],'overlapping resources')
        for key,offset,original in offline_assets.originals(main):
            if key=='common':
                import english_glyphs
                expected=english_glyphs.build(offline_assets.expand(original),out.read('assets/local/font.bin'))
                require(expected==out.read('assets/local/latin.bin'),'English font coverage')
            delta=out.read('assets/local/'+key+'.bin')
            begin=int(cfg[key+'.offset'])-offset
            require(0<=begin and begin+len(delta)<=len(original),key+' range')
            staged=original[:begin]+delta+original[begin+len(delta):]
            cut=offline_assets.segments(original)[0][0]
            expected=offline_assets.replace_controls(key,offline_assets.expand(original))
            require(offline_assets.expand(staged)[cut:]==expected[cut:],key+' contents')
        print('Both languages: verified offline resources',','.join(both))
        glyphs=font.coverage(out.read('assets/local/font.bin'))
        require((int(cfg['strings_60.offset']),int(cfg['strings_60.size']))==coalesced.locate(main),'string position')
        require((int(cfg['font.offset']),int(cfg['font.size']))==(435642889,3875566),'font position')
        pairs=coalesced.decode(out.read('assets/local/strings_60.bin'),source)
        raw_base=coalesced.decode(coalesced.read_resource(main),source)
        base=copy.deepcopy(raw_base)
        enhance.apply_coalesced(base,60)
        import advanced_text
        for fps in enhance.FPS_PROFILES:
            en_expected=copy.deepcopy(raw_base)
            advanced_text.apply(en_expected,'en')
            english_glyphs.select(en_expected)
            enhance.apply_coalesced(en_expected,fps)
            require(en_expected==coalesced.decode(out.read(f'assets/local/english_{fps}.bin'),source),f'English {fps}')
            zh_cur=coalesced.decode(out.read(f'assets/local/strings_{fps}.bin'),source)
            zh_ref=copy.deepcopy(pairs)
            # Only MaxSmoothedFrameRate / MinSmoothedFrameRate differ between FPS profiles
            if fps!=60:
                min_fps='22' if fps<=30 else '30'
                for pth,secs in zh_ref:
                    if pth.endswith('Android-XComEngine.ini'):
                        for sec,rows in secs:
                            if sec=='Engine.Engine':
                                for idx,(k,v) in enumerate(rows):
                                    if k=='MaxSmoothedFrameRate': rows[idx]=(k,str(fps))
                                    elif k=='MinSmoothedFrameRate': rows[idx]=(k,min_fps)
            require(zh_ref==zh_cur,f'Chinese {fps}')
        require(len(pairs)==len(base),'files')
        for (p1,s1),(p2,s2) in zip(base,pairs):
            require(p1==p2 and len(s1)==len(s2),'file structure')
            if not p1.endswith('.int'): require(s1==s2,'gameplay diff in '+p1)
            for (n1,a),(n2,b) in zip(s1,s2):
                require(n1==n2 and len(a)==len(b),'section structure')
                for (k,v),(kk,w) in zip(a,b):
                    require(k==kk,'key')
                    if v==w or p1.endswith('GFxUI.int'): continue
                    tokens=lambda s:sorted(re.findall(r'%[a-zA-Z0-9_]+|<[^>]+>|\{\d+\}',s))
                    require(tokens(v)==tokens(w),k+' token mismatch')
                    require(all(c in glyphs for c in w if c.isprintable() and not c.isspace()),'glyphs '+k)
                    count[p1.split('\\')[-1]]+=1
                    changed.append((k,v,w))
    print(dict(count),len(changed),'changed values, no gameplay or key changes')
    for en in ['SINGLE PLAYER','NEW GAME','LAUNCH MISSION','MOVE','SAVE GAME']:
        require(any(v.upper()==en and w!=v for k,v,w in changed),en)
    badging=subprocess.check_output(['aapt','dump','badging',apk]).decode()
    require("name='local.xcom.LanguageActivity'" in badging,'launcher')
    tree=subprocess.check_output(['aapt','dump','xmltree',apk,'AndroidManifest.xml']).decode()
    require('local.xcom.ReloadActivity' in tree and 'android:process(0x01010011)=":reload"' in tree,'reload')
    require('android:appComponentFactory(0x0101057a)="local.xcom.LaunchFactory"' in tree,'factory')
    require('android:name(0x01010003)="local.xcom.GameApp"' in tree,'application')
    for value in ['INTERNET','READ_PHONE_STATE','GET_ACCOUNTS','READ_EXTERNAL_STORAGE','WRITE_EXTERNAL_STORAGE']:
        require('android.permission.'+value not in badging,value)
    subprocess.run(['apksigner','verify',apk],check=True)
    subprocess.run(['zipalign','-c','4',apk],check=True)
    print('PASS',sha256(Path(apk).read_bytes()).hexdigest())

if __name__=='__main__':
    verify(*sys.argv[1:])
