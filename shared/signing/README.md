# Shared signing key for offline tests

This directory contains a **public test key** for local compatibility tests. A consistent signing identity helps test upgrades between local builds. It does not guarantee that an upgrade will preserve saves.

Anyone can use this key. A matching signature cannot identify the maintainer of an APK. Keep personal and production signing keys outside this repository. See the [Android guidance on publicly known test keys](https://source.android.com/docs/core/ota/sign_builds).

The [XCOM](../../games/xcom-ew/build.py#L176-L179) and [Beat Da Beat](../../games/beat-da-beat/build.py#L17) build scripts look in a local directory by default. They do not automatically select the key in this directory.
