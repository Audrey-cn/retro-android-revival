"""Local Android 17 compatibility build for one exact user-supplied XCOM EW package."""
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import os, hashlib, struct, zlib, sys, secrets, subprocess, tempfile, io, shutil
import enhance

PKG = 'com.tt2kgames.xcomew'
INNER = '4191636713bd3c3a7e7df75b372bcf275a4615c6aba2143887270fb04d54e408'
OBBS = {'main':'aa9dce1991639354cb9d2050fb0b9735046b468a67d6ed0b68f709efb0bf45b8',
        'patch':'5d4ea7424be076724fc977a01622e08d30add8b576f1599aff8cd5f0f6d231fc'}
def require(ok, detail):
    if not ok:
        raise ValueError(detail)

def manifest(data):
    # Keep all existing resource references and names intact. Extend the UTF-16 pool.
    u = lambda b,p: struct.unpack_from('<I',b,p)[0]
    pack = lambda x: struct.pack('<I',x)
    size,n,styles,flags,start,_=struct.unpack_from('<6I',data,12)
    require((n,styles,flags,start)==(96,0,0,412),'unexpected AXML pool')
    pool=bytearray(data[8:8+size])
    names=[]
    for i in range(n):
        off=start+u(pool,28+4*i)
        length=struct.unpack_from('<H',pool,off)[0]
        names.append(pool[off+2:off+2+length*2].decode('utf-16le'))
    offsets=bytearray()
    for value in ('uses-library','org.apache.http.legacy','local.xcom.GameApp','local.xcom.LanguageActivity',
                  'appComponentFactory','local.xcom.LaunchFactory','local.xcom.ReloadActivity',':reload'):
        names.append(value)
        offsets+=pack(len(pool)-start)
        pool+=struct.pack('<H',len(value))+value.encode('utf-16le')+bytes(2)
    pool[start:start]=offsets
    pool+=bytes(-len(pool)%4)
    struct.pack_into('<II',pool,4,len(pool),len(names))
    struct.pack_into('<I',pool,20,start+len(offsets))
    result=bytearray(data[:8])+pool
    ns=names.index('http://schemas.android.com/apk/res/android')
    null=0xffffffff
    def node(kind, payload):
        return struct.pack('<HHIII',kind,16,16+len(payload),2,null)+payload
    def attr(key,raw,typ,value):
        return struct.pack('<IIIHBBI',ns,names.index(key),raw,8,0,typ,value)
    tag=struct.pack('<II',null,names.index('uses-library'))
    lib=names.index('org.apache.http.legacy')
    attrs=attr('name',lib,3,lib)+attr('required',null,18,0)
    library=node(0x102,tag+struct.pack('<6H',20,20,2,0,0,0)+attrs)+node(0x103,tag)
    remove={'android.permission.'+x for x in ('INTERNET','READ_PHONE_STATE','GET_ACCOUNTS',
                                            'WRITE_EXTERNAL_STORAGE','READ_EXTERNAL_STORAGE')}
    p=8+size
    while p<len(data):
        kind,_,sz=struct.unpack_from('<HHI',data,p)
        chunk=bytearray(data[p:p+sz]); p+=sz
        if kind==0x180:
            # Extend the AXML resource map through the new framework attribute.
            require(len(chunk)==116,'unexpected resource map')
            chunk+=bytes((names.index('appComponentFactory')-27)*4)+pack(16844154)
            chunk[4:8]=pack(len(chunk))
        if kind==0x102:
            tag=names[u(chunk,20)]
            idx={names[u(chunk,j+4)]:j for j in range(36,sz,20)}
            if tag=='uses-sdk':
                pos=idx['minSdkVersion']+16
                chunk[pos:pos+4]=pack(26)
                pos=idx['targetSdkVersion']+16
                require(u(chunk,pos)==21,'wrong target')
                chunk[pos:pos+4]=pack(28)
            if tag=='manifest':
                pos=idx['installLocation']+16
                chunk[pos:pos+4]=pack(1) # internalOnly
            if tag=='uses-permission':
                perm=names[u(chunk,idx['name']+16)]
                if perm in remove:
                    require(data[p:p+2]==b'\x03\x01','expected permission end')
                    p+=u(data,p+4)
                    remove.remove(perm)
                    continue
            if tag=='application':
                a=names.index('local.xcom.GameApp')
                # Attribute records are ordered by Android resource ID.
                require(set(idx)=={'label','icon','networkSecurityConfig'},'unexpected application attrs')
                factory=names.index('local.xcom.LaunchFactory')
                chunk[36:]=b''.join([chunk[idx[k]:idx[k]+20] for k in ('label','icon')]+[
                    attr('name',a,3,a),chunk[idx['networkSecurityConfig']:idx['networkSecurityConfig']+20],
                    attr('appComponentFactory',factory,3,factory)])
                struct.pack_into('<H',chunk,28,len(idx)+2)
                chunk[4:8]=pack(len(chunk))
                chunk+=library
                # Dedicated private, short-lived foreground activity. It survives
                # the engine's shutdown when a language change is confirmed.
                act=pack(names.index('activity'))
                tag=pack(null)+act
                attrs=(attr('name',names.index('local.xcom.ReloadActivity'),3,names.index('local.xcom.ReloadActivity'))
                       +attr('process',names.index(':reload'),3,names.index(':reload'))
                       +attr('screenOrientation',null,0x10,6))
                chunk+=node(0x102,tag+struct.pack('<6H',20,20,3,0,0,0)+attrs)+node(0x103,tag)
            if tag=='activity' and names[u(chunk,idx['name']+16)]=='UE3JavaApp':
                if 'clearTaskOnLaunch' in idx:
                    pos=idx['clearTaskOnLaunch']+16
                    chunk[pos:pos+4]=pack(0) # false: never wipe running game when returning from home
                if 'configChanges' in idx:
                    pos=idx['configChanges']+16
                    chunk[pos:pos+4]=pack(0x5ff0) # handle screen-off / lockscreen rotation without recreating UE3JavaApp
            if tag=='activity' and names[u(chunk,idx['name']+16)]=='cc.ccplay.activity.WelcomeActivity':
                # Keep the original data validation activity as an internal explicit target.
                result.extend(chunk)
                result.extend(node(0x103,chunk[16:24]))
                at=idx['name']
                ix=names.index('local.xcom.LanguageActivity')
                chunk[at:at+20]=attr('name',ix,3,ix)
        result+=chunk
    require(not remove,'unknown permission set')
    result[4:8]=pack(len(result))
    return result

def dex(original):
    d=bytearray(original)
    def patch(at,expected,value):
        before=bytes.fromhex(expected)
        after=bytes.fromhex(value)
        require(d[at:at+len(before)]==before and len(after)<=len(before),f'wrong code at {at:x}')
        d[at:at+len(before)]=after.ljust(len(before),b'\0')
    # Use the existing per-file OBB length checks directly, without requesting
    # deprecated broad storage access. No change to the downloader's validation.
    patch(0x45e08e,'1223','2813')
    # Diagnostic-only TelephonyManager.getDeviceId calls are illegal without
    # privileged access on modern Android. Leave the log value empty.
    patch(0x6f9566,'6e10 192d 0500 0c00','1200')
    patch(0x6f30ca,'6e10 192d 0700 0c07','1207')
    # UE3JavaApp.systemStartupCheck: move-result v0, v1=this. Use
    # this.getExternalFilesDir(null) for writable game files, not for the OBBs.
    patch(0x6fe4a2,'0a11 0200 1100 0801 1400 5c10 ea54 2211 c71c 7601 4fd3 1100 7100 be05 0000 0c12',
          '0a00 0801 1400 5c10 ea54 1200 6e20 0902 0100 0c12 2211 c71c 7601 4fd3 1100')
    # No surface during a lifecycle transition is not a failed buffer swap.
    # Return false on failure after the first eglGetError (which consumes it).
    # Successful swaps reset the error counter. Keep the consecutive-failure limit.
    patch(0x6fe182,'3801 0e00','3801 2a00')
    patch(0x6fe19a,'3901 6900','3901 3c00')
    patch(0x6fe210,original[0x6fe210:0x6fe26c].hex(),'0f00 5940 e054 1210 0f00')
    # Both languages use the same INT save format. Only the private, fully
    # verified Chinese resource copy can override the original main OBB path.
    # Reuse the final path logging block after UE3 assembles both filenames.
    patch(0x6f7f66,original[0x6f7f66:0x6f7f96].hex(),
          '1a02 ea58 5443 d054 7120 6ed3 3200 0c02 5b42 d054')
    patch(0x6fb33e,original[0x6fb33e:0x6fb362].hex(),'1a0b 709a')
    # No internet in this build. Do not tell the engine it can use Wi-Fi.
    patch(0x6fc090,'1a02 f491','2827')
    # Preserve the default clock estimate if a restricted sysfs file is empty.
    patch(0x6f8832,'6e10 66d3 0000 0c04 28f8','1a04 3f07 1104')
    # On this device onUserLeaveHint during startup calls SetInterruption
    # before UE3 can acknowledge. Let the existing pause/resume state machine
    # handle that lifecycle change instead of force-killing our own process.
    for at in (0x6fbb7c,0x6fbc8c):
        patch(at,'7100 4106 0000 0a02 7110 4006 0200','')
    # On Android 17 screen-off/unlock, unMakeCurrent() can throw IllegalArgumentException
    # when eglDisplay is already released; do not killProcess(myPid()) and trigger a cold reboot.
    patch(0x6fe804,'7100 4106 0000 0a01 7110 4006 0100','')
    # In an offline app NetworkInterface.getNetworkInterfaces() can be null.
    # Reuse the original no-address result without probing the network.
    patch(0x6fc468,'1203 1a09 c322','1203 1103')
    # Skip only the static splash artwork. Keep progress, the OBB checks,
    # input setup, HideSplash cleanup and the movie playback lifecycle.
    patch(0x6fb434,'0200 1400','2900 9f00')
    patch(0x6f9284,'1a05 027a','0e00')
    import offline_java
    offline_java.apply(patch)
    # Preserve the aspect-fit movie surface. GameApp scales the centered surface after layout.
    d[12:32]=hashlib.sha1(d[32:]).digest()
    struct.pack_into('<I',d,8,zlib.adler32(d[12:]))
    return d

def build(source,output,main):
    with ZipFile(source) as z:
        game=z.read('assets/infoplay')
    require(hashlib.sha256(game).hexdigest()==INNER,'unrecognized inner game APK')
    keys=Path.home()/'.local/share/xcom-android17'
    keys.mkdir(mode=0o700,parents=True,exist_ok=True)
    key=keys/'offline.p12'
    password=keys/'sign.pass'
    run=lambda *args:subprocess.run(list(map(str,args)),check=True)
    if not key.exists():
        if not password.exists():
            password.write_text(secrets.token_hex(24)+'\n')
        run('keytool','-genkeypair','-keystore',key,'-storepass:file',password,
            '-alias','offline','-keyalg','RSA','-keysize','3072','-validity','10000',
            '-dname','CN=XCOM Local Offline')
    with tempfile.TemporaryDirectory() as tmp:
        unsigned=Path(tmp)/'unsigned.apk'
        aligned=Path(tmp)/'aligned.apk'
        signed=Path(tmp)/'signed.apk'
        from localize import localized_assets
        root=Path(__file__).resolve().parent
        sdk=Path(os.environ['ANDROID_HOME'])/'platforms/android-36/android.jar'
        classes=Path(tmp)/'classes'
        classes.mkdir()
        run('javac','--release','8','-encoding','UTF-8','-cp',sdk,'-d',classes,
            root/'LanguageActivity.java',root/'GameApp.java',root/'LaunchFactory.java',
            root/'ReloadActivity.java',root/'Advanced.java',root/'DebugOverlay.java',root/'XComUi.java')
        run('d8','--min-api','26','--lib',sdk,'--output',tmp,*sorted(classes.rglob('*.class')))
        run('dexdump','-c',Path(tmp)/'classes.dex')
        ndk_clang=next((Path(os.environ['ANDROID_HOME']).parent/'NDK'/'toolchains'/'llvm'/'prebuilt').glob('*/bin/armv7a-linux-androideabi21-clang'))
        debug_so=Path(tmp)/'libxcomdebug.so'
        run(ndk_clang,'-shared','-fPIC','-O2','-Wall',root/'xcomdebug.c','-llog','-ldl','-lGLESv2','-lEGL','-o',debug_so)
        with ZipFile(io.BytesIO(game)) as apk,ZipFile(unsigned,'w') as dst:
            for item in apk.infolist():
                name=item.filename
                if name.startswith(('META-INF/','.idea/')): continue
                data=apk.read(item)
                if name=='AndroidManifest.xml': data=manifest(data)
                if name=='classes.dex': data=dex(data)
                if name==enhance.ENGINE_PATH: data=enhance.patch_engine(data)
                if name=='assets/obb.json': data=data.replace(b'android/obb/',b'Android/obb/')
                if name=='resources.arsc' or name.endswith('.mp4'): item.compress_type=ZIP_STORED
                dst.writestr(item,data)
            dst.write(Path(tmp)/'classes.dex','classes2.dex',compress_type=8)
            dst.write(debug_so,'lib/armeabi-v7a/libxcomdebug.so',compress_type=8)
            for name,b in localized_assets(main,source).items():
                dst.writestr('assets/local/'+name,b,compress_type=8)
        with ZipFile(unsigned) as verify:
            path=Path(tmp)/'patched.dex'
            path.write_bytes(verify.read('classes.dex'))
            run('dexdump','-c',path)
        run('zipalign','-f','4',unsigned,aligned)
        run('apksigner','sign','--ks',key,'--ks-pass','file:'+str(password),
            '--v4-signing-enabled','false','--out',signed,aligned)
        run('zipalign','-c','4',signed)
        run('apksigner','verify','--verbose','--print-certs',signed)
        shutil.copyfile(signed,output)
        print('APK SHA-256',hashlib.sha256(Path(output).read_bytes()).hexdigest())

if __name__=='__main__':
    os.umask(0o077)
    build(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
