"""Construct versioned, fixed-length overlays for a private copy, without modifying the original."""
import copy
import hashlib
from pathlib import Path
import re
import runpy
import coalesced
import font
import enhance

def localized_assets(main,source):
    raw=coalesced.read_resource(main)
    tree=coalesced.decode(raw,source)
    if coalesced.encode(tree,source)!=raw:
        raise ValueError('English round-trip failed')
    mapping={}
    for name in sorted(Path(__file__).parent.glob('translations_*.py')):
        mapping.update(runpy.run_path(str(name))['TRANSLATIONS'])
    lower={k.casefold():v for k,v in mapping.items() if k.strip() and len(k)>1}
    rendered=[]
    changes=0
    for path,sections in tree:
        if not path.lower().endswith('.int'):
            continue
        count=0
        for section,items in sections:
            if section=='UICredits':
                continue
            for i,(key,value) in enumerate(items):
                if path.endswith('GFxUI.int'):
                    out={'FontLib':'gfxfonts_jp.fonts_jp','NormalFont':'DFPGothicP-W5,Normal',
                         'TitleFont':'DFPGothicP-W5,Medium','ProtoFont':'DFPGothicP-W5,Normal'}.get(key,value)
                else:
                    out=mapping.get(value)
                    if (section,key)==('XGMissionControlUI','m_strLabelAssault'): out='突袭'
                    if (section,key)==('XGScreenMgr','m_aResourceTypeNames[eResource_Money]'): out='资金'
                    if out is None:
                        out=lower.get(value.strip().casefold())
                        if out is None: continue
                        out=value[:len(value)-len(value.lstrip())]+out+value[len(value.rstrip()):]
                    if value==out or not value.strip(): continue
                    tokens=lambda s:sorted(re.findall(r'%[a-zA-Z0-9_]+|<[^>]+>|\{\d+\}',s))
                    if tokens(value)!=tokens(out):
                        print('Skipping placeholder mismatch',section,key)
                        continue
                    count+=1
                    rendered.append(out)
                items[i]=(key,out)
        if count: print(path.split('\\')[-1],count,flush=True)
        changes+=count
    print('Changed string entries:',changes)
    so,size=coalesced.locate(main)
    import advanced_text
    rendered.append(advanced_text.apply(tree,'zh'))
    english=coalesced.decode(raw,source)
    advanced_text.apply(english,'en')
    import english_glyphs
    english_glyphs.select(english)
    locale_blobs=[]
    for fps in enhance.FPS_PROFILES:
        zh_t=copy.deepcopy(tree)
        enhance.apply_coalesced(zh_t,fps)
        zh_b=coalesced.encode(zh_t,source,size)
        if zh_t!=coalesced.decode(zh_b,source): raise ValueError(f'Chinese {fps} round-trip failed')
        en_t=copy.deepcopy(english)
        enhance.apply_coalesced(en_t,fps)
        en_b=coalesced.encode(en_t,source,size)
        if en_t!=coalesced.decode(en_b,source): raise ValueError(f'English {fps} round-trip failed')
        locale_blobs.append((f'strings_{fps}',so,zh_b))
        locale_blobs.append((f'english_{fps}',so,en_b))
    fo=435642889
    with open(main,'rb') as f:
        f.seek(fo)
        original=f.read(3875566)
    graphic=font.patch_font(original,''.join(rendered))
    if len(graphic)!=len(original): raise ValueError('Font length changed')
    assets={}
    from offline_assets import overlays, originals, expand
    kind,_,ui=next(originals(main))
    if kind!='common': raise ValueError('Expected common movie package')
    latin=english_glyphs.build(expand(ui),graphic)
    import struct
    off_to_entry={}
    with open(main,'rb') as f:
        assert f.read(7)==b'XComOBB'
        cnt,=struct.unpack('<I',f.read(4))
        for _ in range(cnt):
            nl,=struct.unpack('<I',f.read(4))
            nm=f.read(nl)[:-1].decode('utf-8','replace')
            o,s=struct.unpack('<QI',f.read(12))
            off_to_entry[o]=nm
    common=list(overlays(main))
    cfg='both='+','.join(key for key,_,_ in common)+'\n'
    for key,offset,data in locale_blobs+[('font',fo,graphic),('latin',fo,latin)]+common:
        assets[key+'.bin']=data
        entry=off_to_entry.get(offset,'')
        entry_esc=entry.replace('\\','\\\\')
        cfg+=f'{key}.offset={offset}\n{key}.size={len(data)}\n{key}.sha={hashlib.sha256(data).hexdigest()}\n'
        if entry: cfg+=f'{key}.entry={entry_esc}\n'
    revision=hashlib.sha256(cfg.encode()).hexdigest()[:16]
    assets['config.properties']=(cfg+'revision='+revision+'\n').encode('ascii')
    print('revision',revision)
    return assets
