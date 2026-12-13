"""Local labels for the third mobile Options tab, in either Coalesced overlay."""

_LABELS = {
    "en": ("Advanced", "Local Settings", "English"),
    "zh": ("高级", "本机设置", "简体中文"),
}


def apply(tree, lang):
    """Replace only the Options labels in place and return the font sample."""
    tab, label, button = _LABELS[lang]
    # SetFacebookLogButton selects one of two keys based on account state.
    # Neither path should display an account action on the local language page.
    values = {
        "Mob_menu_option_social": tab,
        "Mob_menu_option_facebook_name": label,
        "Mob_menu_option_facebook_login": button,
        "Mob_menu_option_facebook_logoff": button,
    }
    matches = []
    for path, sections in tree:
        if path.replace("\\", "/").rsplit("/", 1)[-1] != "XComMobileLoc.int":
            continue
        for section, items in sections:
            if section == "TacticalHud":
                matches.extend((items, i, key) for i, (key, _) in enumerate(items) if key in values)
    if len(matches) != len(values) or {key for _, _, key in matches} != set(values):
        raise ValueError("Unexpected mobile Options label keys")
    for items, i, key in matches:
        items[i] = (key, values[key])
    return tab + label + button + ("修改设置" if lang == "zh" else "Settings")
