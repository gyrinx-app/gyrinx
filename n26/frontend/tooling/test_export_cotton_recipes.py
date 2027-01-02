from itertools import product

from n26.frontend.tooling.export_cotton_recipes import classes, recipes


def test_link_tones_and_underlines_match_cotton():
    from n26.designsystem.catalog import BY_SLUG
    from n26.frontend.tooling.export_cotton_recipes import classes

    links = recipes()
    options = BY_SLUG["link"].api.enums
    for tone in options["tone"]:
        key = "link" if tone == "accent" else "link" + tone.title()
        for underline in options["underline"]:
            source = f'<c-n26.link href="/" tone="{tone}" underline="{underline}">Name</c-n26.link>'
            anchor, text = classes(source, "a", "span")
            assert links[key][0] == anchor
            assert links["linkUnderline"][underline] == text
            if underline == "hover":
                assert links[key][1] == text


def test_user_link_wrapping_preserves_the_default_name_and_badge_recipe():
    user = recipes()["userLink"]
    (normal,) = classes('<c-n26.user-link href="/u/" tone="current" />', "a")
    (wrapped,) = classes(
        '<c-n26.user-link href="/u/" tone="current" :wrap="True" />', "a"
    )
    assert normal == user["link"]
    assert "whitespace-nowrap" in normal
    assert "wrap-anywhere" not in normal
    assert "max-w-full" in wrapped and "whitespace-normal!" in wrapped
    assert wrapped == f"{normal} {user['wrap']}"


def test_changelog_recipes_keep_cotton_badge_and_sidebar_classes():
    got = recipes()
    assert got["badge"].keys() == got["badgeLink"]["soft"].keys()
    assert "bg-sky-600" in got["badgeLink"]["solid"]["sky"]
    assert "bg-amber-100" in got["badgeLink"]["soft"]["amber"]
    assert "bg-ink-700" in got["badgeLink"]["solid"]["ink"]
    assert "dark:bg-ink-300" in got["badgeLink"]["solid"]["ink"]
    assert "is-current" in got["navlistSidebar"]["current"]
    assert "n26-clamp-2" in got["changelog"]["summary"]
    assert got["changelog"]["body"].startswith("rich-text")
    assert got["changelog"]["alignedSection"] == "flex flex-col"
    assert "gap-2" not in got["changelog"]["alignedSection"]
    assert "border-b-2" in got["changelog"]["alignedHeader"]
    assert got["changelog"]["alignedHeading"].startswith("text-sm font-medium")
    assert got["changelog"]["alignedViewAll"] == "text-sm"
    assert got["changelog"]["alignedList"].endswith("border-b border-box-border")
    assert "border-y" not in got["changelog"]["alignedList"]


def test_layout_recipes_match_the_wrappers_recognised_by_the_design_check():
    assert recipes()["layout"] == {
        "tight-stack": "space-y-1",
        "compact-stack": "space-y-2",
        "stack": "space-y-3",
        "roomy-stack": "space-y-4",
        "generous-stack": "space-y-5",
        "spacious-stack": "space-y-6",
        "page-stack": "space-y-8",
        "inline": "flex flex-wrap items-center gap-2",
        "inline-stretch": "flex flex-wrap gap-2",
        "inline-roomy": "flex flex-wrap items-center gap-3",
        "split": "flex flex-wrap items-center justify-between gap-3",
    }


def test_model_preview_recipes_preserve_cotton_characteristic_states():
    card = recipes()["modelPreview"]
    assert "rounded-box" in card["root"]
    assert "overflow-x-auto" in card["weaponRoot"]
    assert "border-l" not in card["stats"]["00"]["th"]
    assert "border-l" in card["stats"]["10"]["th"]
    assert "bg-ink-500/10" in card["stats"]["01"]["td"]
    assert "min-w-0" in card["names"]


def test_icon_recipes_keep_their_svg_geometry():
    icons = recipes()["icons"]

    assert [element["tag"] for element in icons["user-round"]] == ["circle", "path"]
    assert [element["tag"] for element in icons["search"]] == ["path", "circle"]
    assert [element["tag"] for element in icons["x"]] == ["path", "path"]
    assert [element["tag"] for element in icons["info"]] == [
        "circle",
        "path",
        "path",
    ]


def test_site_nav_supplies_its_own_dark_surface_in_light_pages():
    (header,) = classes('<c-n26.site.nav class="rounded-box" />', "header")
    assert {"rounded-box", "dark"} <= set(header.split())


def test_site_nav_replaces_the_account_name_and_menu_marks_in_narrow_headers():
    trigger = recipes()["siteNavTrigger"]

    assert "@min-[40rem]/site:hidden" in trigger["mobileIcon"].split()
    assert "@min-[40rem]/site:inline" in trigger["name"].split()
    assert "@max-[40rem]/site:hidden" in trigger["icons"].split()
    assert "@max-[20rem]/site:static" in trigger["badge"].split()


def test_form_recipes_keep_the_cotton_controls_and_toggle_layout():
    form = recipes()

    assert "focus-ring" in form["input"]["control"]
    assert "bg-accent" in form["switch"]["trackChecked"].split()
    assert form["switch"]["thumbChecked"] == "translate-x-[1.375rem]"
    assert form["switch"]["sizes"]["sm"]["track"] == "h-5 w-9"
    assert "accent-muted" in form["switch"]["trackCheckedMuted"]
    assert "disabled:cursor-not-allowed" in form["switch"]["track"]
    assert "justify-between" in form["field"]["toggleRow"]
    assert "shrink-0" in form["field"]["toggleControl"]


def test_switch_recipe_gives_enabled_tracks_and_their_labels_pointer_feedback():
    switch = recipes()["switch"]
    track = switch["track"].split()
    assert "peer/switch" in switch["control"].split()
    for state, colour in (("hover", "hover"), ("active", "pressed")):
        assert f"available:{state}:bg-(--switch-{colour})" in track
        assert f"available:peer-{state}/switch:bg-(--switch-{colour})" in track
        for variant in ("trackUnchecked", "trackChecked", "trackCheckedMuted"):
            assert f"[--switch-{colour}:" in switch[variant]


def test_radio_card_recipes_keep_the_cotton_layout_and_states():
    form = recipes()
    radio = form["radioCards"]

    assert radio["group"]["gridTemplateColumns"] == (
        "repeat(auto-fit, minmax(min(100%, var(--radio-card-min)), 1fr))"
    )
    enabled = radio["card"]["enabled"].split()
    disabled = radio["card"]["disabled"].split()
    assert "cursor-pointer" in enabled
    for state in (enabled, disabled):
        assert "has-[>input:disabled,>label>input:disabled]:cursor-not-allowed" in state
    assert "opacity-50" not in enabled
    assert "opacity-50" in disabled
    assert "wrap-anywhere" in radio["card"]["content"]
    assert "truncate" in radio["card"]["labelUnwrapped"]
    assert "truncate" not in radio["card"]["label"]
    assert "whitespace-nowrap" not in radio["card"]["flairText"]
    assert "n26-icon-inline" in radio["card"]["flairUnwrapped"]
    assert "ml-1.5" in radio["card"]["flair"]
    assert "bg-amber-100" in form["badge"]["amber"]


def test_button_sizes_and_appearances_match_cotton():
    from n26.designsystem.catalog import BY_SLUG

    # Take the supported options from the public API, independently of the
    # lists in the exporter. Class order can differ without affecting CSS.
    options = BY_SLUG["button"].api.enums
    buttons = recipes()["buttons"]
    elements = (("link", "a", 'href="/"'), ("button", "button", ""))
    for size, variant, element, outlined, compact in product(
        options["size"], options["variant"], elements, (False, True), (False, True)
    ):
        kind, tag, href = element
        style = "outlined" if outlined else "plain"
        narrow = compact and variant not in ("text", "text-danger")
        widths = buttons["compact" if narrow else "sizes"]
        expected = classes(
            f'<c-ui.button {href} variant="{variant}" size="{size}" '
            f':outlined="{outlined}" :compact="{compact}">Save</c-ui.button>',
            tag,
        )[0]
        actual = f"{buttons[kind][style][variant]} {widths[size]}"
        assert sorted(actual.split()) == sorted(expected.split()), (
            size,
            variant,
            kind,
            style,
            compact,
        )


def test_action_menu_recipe_reads_the_kit_dropdown():
    form = recipes()
    menu = form["actionMenu"]

    assert menu["separator"] == "h-px my-1 bg-ink-200 dark:bg-ink-700"
    assert "z-50" in menu["panel"]
    assert "overscroll-contain" in menu["panel"]
    assert "text-left" in menu["panel"]
    assert "focus-visible:bg-ink-100" in menu["item"]
    assert "text-red-600" in menu["itemDanger"]
    assert "text-red-600" not in menu["item"]
    assert menu["itemLabel"] == "flex-1"
    assert [e["tag"] for e in form["icons"]["ellipsis-vertical"]] == ["circle"] * 3


def test_recipe_export_does_not_require_the_manifest_it_is_about_to_build(monkeypatch):
    from n26.core.templatetags import react

    def unavailable():
        raise AssertionError("The initial recipe export cannot read a Vite manifest")

    monkeypatch.setattr(react, "_manifest", unavailable)
    exported = recipes()
    assert exported["modelHeader"]
    assert exported["toggle"]
