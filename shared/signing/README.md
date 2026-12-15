# Shared Community Offline Sideloading Keystore

This directory contains the self-signed test/offline PKCS12 keystore (`CN=XCOM Local Offline`, alias `offline`) used for local sideloading builds in `retro-android-revival`.

- **Purpose**: Keeping a consistent public community test key allows `adb install -r` in-place upgrades on Android 17 (Scoped Storage) without uninstalling or wiping existing game saves.
- **Security Note**: This is **not** a Google Play production key or private credential — it is intentionally shared like AOSP `testkey` for local hobbyist sideloading only.
