# Retro Android Revival

Legacy Android game compatibility, power optimization, and preservation research lab for modern Android devices (tested on Redmi K90 Pro Max / Android 17 / Snapdragon 8 Elite).

> See [LEGAL.md](LEGAL.md) for strict copyright and licensing boundaries. No proprietary APKs, OBBs, game assets, or signing keys are stored in this repository.

## Supported Titles

| Game | Engine / ABI | Key Enhancements | Directory |
| --- | --- | --- | --- |
| **XCOM: Enemy Within (1.7.0)** | UE3 / `armeabi-v7a` | 60/90 FPS + `FRingBuffer` NOP + LTPO & smart-idle (`9.53 W → 2.11 W` battle / `1.84 W` base), GLES2 CAS+ACES Post-FX, 16:9 full-screen stretch-fill, lockscreen keep-alive, first-boot crash fix, full Simplified Chinese + 717 voice subtitles, `-57%` storage, holographic UI & single-page edge-snap `DEV` panel | [games/xcom-ew](games/xcom-ew/) |
| **Beat Da Beat** | Unity IL2CPP / `arm64-v8a` | Official naming (`Beat Da Beat` `1.0.0`), neon edge-snap single-page 3-column debug/cheat overlay via IL2CPP runtime bridge | [games/beat-da-beat](games/beat-da-beat/) |

## Shared Tooling

- [shared/perf/measure_power.sh](shared/perf/measure_power.sh) — Standardized 10-second Perfetto `android.power` wattage & temperature benchmark over ADB.
