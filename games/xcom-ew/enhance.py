"""60 FPS, higher graphics defaults and an event-driven render ring buffer wait.

Fixed-length edits only: the Coalesced slot size and the engine file size never change.
"""
import hashlib

ENGINE_PATH = 'lib/armeabi-v7a/libUnrealEngine3.so'
ENGINE_SHA = '75d09ede623124d882f1a9de0f9a54977f282a6a9a420be610ab3c2dbc7b74bb'
NOP = bytes.fromhex('00f020e3')
# (file offset == vaddr in the first LOAD segment, expected bytes, replacement bytes)
ENGINE_PATCHES = [
    # FRingBuffer::AllocationContext::Commit: popeq -> always signal the consumer event
    (0x00b2d068, bytes.fromhex('3880bd08'), NOP),
    # FRingBuffer::WaitForRead: beq appSleep(0) busy path -> always wait on the event
    (0x00b2d190, bytes.fromhex('0600000a'), NOP),
]

def patch_engine(data):
    if hashlib.sha256(data).hexdigest() != ENGINE_SHA:
        raise ValueError('unexpected engine')
    out = bytearray(data)
    for at, expected, replacement in ENGINE_PATCHES:
        if bytes(out[at:at + 4]) != expected:
            raise ValueError(f'unexpected engine code at {at:x}')
        out[at:at + 4] = replacement
    return bytes(out)

ENGINE_INI = 'Android-XComEngine.ini'
SYSTEM_INI = 'Android-XComSystemSettings.ini'
FPS_PROFILES = (30, 60, 90)

# Conservative set: frame rate, anisotropy, memory budget, CPU-side animation quality,
# plus safe visual polish (particle distortion, smoother bloom).
# Official Android 1.7.0 profiles set DynamicShadows=False on almost all Android devices;
# K90's Adreno 840 exceeds the 2014 device tiers and hits UE3's legacy GLES2 modulated shadow path
# which flickers during camera pan. Match the official Android DynamicShadows=False path for
# zero flicker and lowest power draw.
def _plan(max_fps=60):
    min_fps = '22' if max_fps <= 30 else '30'
    return [
        (ENGINE_INI, 'Engine.Engine', 'MaxSmoothedFrameRate', '30', str(max_fps)),
        (ENGINE_INI, 'Engine.Engine', 'MinSmoothedFrameRate', '22', min_fps),
        (ENGINE_INI, 'ALAudio.ALAudioDevice', 'MaxChannels', '32', '64'),
        (SYSTEM_INI, 'SystemSettings', 'MobileModShadows', 'True', 'False'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'MobileModShadows', 'True', 'False'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'DynamicShadows', 'True', 'False'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'MaxAnisotropy', '2', '16'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'DropParticleDistortion', 'TRUE', 'FALSE'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'MaxFilterBlurSampleCount', '4', '8'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'MobileMaxMemory', '300', '1500'),
        (SYSTEM_INI, 'SystemSettingsMobile', 'MemoryDetailMode', '1', '2'),
    ]
_OPTIONAL = [(s, k, o, n)
             for s in ('SystemSettingsAndroidCPU', 'SystemSettingsAndroidCPU_Performance1',
                       'SystemSettingsAndroidCPU_Performance2')
             for k, o, n in (('SkipIdleAnimation', 'True', 'False'), ('HQOptimizeFlag', 'True', 'False'))]

def apply_coalesced(tree, max_fps=60):
    plan = _plan(max_fps)
    count = 0
    for path, sections in tree:
        name = path.split('\\')[-1]
        if name not in (ENGINE_INI, SYSTEM_INI):
            continue
        for section, rows in sections:
            for i, (key, value) in enumerate(rows):
                for f, s, k, old, new in plan:
                    if f == name and s == section and k == key:
                        if value != old:
                            raise ValueError(f'unexpected {section}.{key}={value}')
                        rows[i] = (key, new)
                        count += 1
                        break
                else:
                    if name == SYSTEM_INI:
                        for s, k, old, new in _OPTIONAL:
                            if s == section and k == key and value == old:
                                rows[i] = (key, new)
                                count += 1
                                break
    if count < len(plan):
        raise ValueError('missing expected engine settings')
    return count
