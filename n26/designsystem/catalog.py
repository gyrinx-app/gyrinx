from __future__ import annotations

from dataclasses import dataclass

from django.utils.text import slugify

from . import introspect
from .demos import REACT_ROOT, Demo, demos_for


@dataclass(frozen=True)
class Part:
    tag: str
    template: str
    summary: str
    required: bool = False


@dataclass(frozen=True)
class Component:
    slug: str
    summary: str
    tag: str = ""
    template: str = ""
    notes: str = ""

    needs: tuple[str, ...] = ()

    parts: tuple[Part, ...] = ()

    react_only: tuple[str, ...] = ()
    react_adapters: tuple[str, ...] = ()
    react_alternatives: tuple[str, ...] = ()
    react_note: str = ""
    full_width_preview: bool = False

    @property
    def api(self) -> introspect.ComponentApi | None:
        return introspect.api_for(self.template) if self.template else None

    @property
    def part_apis(self) -> list[tuple[Part, introspect.ComponentApi | None]]:
        return [(part, introspect.api_for(part.template)) for part in self.parts]

    @property
    def demos(self) -> tuple[Demo, ...]:
        return demos_for(self.slug)

    @property
    def react_demos(self) -> tuple[Demo, ...]:
        if not (REACT_ROOT / self.slug).is_dir():
            return ()
        return tuple(demo for demo in self.demos if demo.react_example)

    @property
    def paired_demos(self) -> tuple[Demo, ...]:
        return tuple(demo for demo in self.react_demos if demo.template_name)

    @property
    def react_mounts(self) -> tuple[str, ...]:
        if not self.template:
            return ()
        return introspect.react_mounts(
            (self.template, *(part.template for part in self.parts))
        )

    @property
    def react_label(self) -> str:
        if self.react_only:
            return "React only"
        if self.react_mounts:
            return "Mounts React"
        if self.react_adapters:
            return "React adapters"
        if self.react_alternatives:
            return "React alternative"
        return ""

    @property
    def title(self) -> str:
        return self.slug.replace("-", " ").capitalize()

    @property
    def primary_react_names(self) -> tuple[str, ...]:
        return self.react_only or self.react_adapters

    @property
    def react_names(self) -> tuple[str, ...]:
        return self.primary_react_names + self.react_alternatives

    @property
    def family(self) -> Family:
        return FAMILY_BY_SLUG[self.slug]

    @property
    def search_term(self) -> str:
        family = self.family
        terms = (
            self.slug,
            self.tag,
            family.level.name,
            family.scope,
            family.name,
            self.summary,
            family.legacy_anchor,
            *self.react_names,
        )
        return " ".join(filter(None, terms)).lower()


@dataclass(frozen=True)
class Level:
    name: str
    blurb: str

    @property
    def anchor(self) -> str:
        return slugify(self.name)

    @property
    def families(self) -> list[Family]:
        return [family for family in FAMILIES if family.level == self]

    @property
    def count(self) -> int:
        return sum(len(family.slugs) for family in self.families)

    @property
    def paired_components(self) -> list[Component]:
        return [
            item
            for family in self.families
            for item in family.components
            if item.paired_demos
        ]


@dataclass(frozen=True)
class Family:
    level: Level
    name: str
    slugs: tuple[str, ...]
    scope: str = ""
    legacy_anchor: str = ""

    @property
    def panels(self) -> bool:
        return self.scope == "Panels"

    @property
    def components(self) -> list[Component]:
        return [BY_SLUG[slug] for slug in self.slugs]

    @property
    def anchor(self) -> str:
        return self.legacy_anchor or slugify(f"{self.level.name}-{self.name}")


FOUNDATIONS = Level("Foundations", "Choose type, icons and colours.")
PRIMITIVES = Level("Primitives", "Start with a single action, control or label.")
LAYOUT = Level("Layout", "Arrange a page, a section or a group of fields.")
COMPONENTS_LEVEL = Level(
    "Components", "Add a control, a navigation aid or a way to present data."
)
COMPOSITIONS = Level(
    "Compositions", "Combine controls, summarise information or build a complete panel."
)
PATTERNS = Level("Patterns", "Guide someone through a choice, search or confirmation.")
PAGES = Level(
    "Pages", "See how the pieces work together across a screen or a printed sheet."
)


ALPINE = "Alpine.js"
KIT_JS = "cotton-ui.js"
COLLAPSE = "@alpinejs/collapse"
FOCUS = "@alpinejs/focus"


# Catalogue order is independent of the implementation records below.
FAMILIES = (
    Family(FOUNDATIONS, "Building blocks", ("typography", "icon", "color-swatch")),
    Family(
        PRIMITIVES,
        "Actions and labels",
        ("button", "link", "label", "description", "error"),
    ),
    Family(
        PRIMITIVES,
        "Form controls",
        (
            "input",
            "textarea",
            "select",
            "checkbox",
            "radio",
            "radio-option",
            "switch",
            "range",
        ),
        legacy_anchor="forms",
    ),
    Family(
        PRIMITIVES,
        "Status and separation",
        ("badge", "count-badge", "progress", "spinner", "divider"),
    ),
    Family(LAYOUT, "Page structure", ("layout", "flow-layout", "tab-strip", "section")),
    Family(
        LAYOUT,
        "Form structure",
        ("form-section", "form-fieldset", "divided-list"),
    ),
    Family(
        COMPONENTS_LEVEL,
        "Actions",
        ("share", "dropdown", "action-menu", "composer"),
        legacy_anchor="actions",
    ),
    Family(
        COMPONENTS_LEVEL,
        "Links and identity",
        (
            "color-name",
            "color-link",
            "flair-link",
            "user-link",
            "founding-mark",
            "avatar",
        ),
    ),
    Family(
        COMPONENTS_LEVEL,
        "Dates, text and media",
        (
            "field",
            "datepicker",
            "calendar",
            "colour-picker",
            "picture-input",
            "rich-text",
        ),
    ),
    Family(
        COMPONENTS_LEVEL,
        "Choices and toggles",
        (
            "menu",
            "combobox",
            "toggle",
            "filter-select",
            "radio-cards",
            "tick-list",
            "checkbox-card",
        ),
    ),
    Family(
        COMPONENTS_LEVEL,
        "Search and filters",
        ("search-bar", "filter-menu", "range-menu"),
    ),
    Family(
        COMPONENTS_LEVEL,
        "Navigation",
        (
            "navbar",
            "nav",
            "navlist",
            "breadcrumbs",
            "pagination",
            "scrollspy",
            "section-nav",
            "tab-links",
            "quick-switcher",
            "site-edition-toggle",
        ),
        legacy_anchor="navigation",
    ),
    Family(
        COMPONENTS_LEVEL,
        "Content and data",
        (
            "card",
            "bevelled-card",
            "table",
            "prose",
            "about",
            "name-list",
            "tally",
            "statline",
            "sortable-table",
            "changelog",
        ),
        legacy_anchor="data-display",
    ),
    Family(
        COMPONENTS_LEVEL,
        "Feedback",
        ("alert", "toast", "tooltip", "deferred", "coming-soon", "site-announcement"),
        legacy_anchor="feedback",
    ),
    Family(
        COMPONENTS_LEVEL,
        "Disclosure",
        ("tabs", "accordion", "collapse", "campaign-description"),
        legacy_anchor="disclosure",
    ),
    Family(
        COMPONENTS_LEVEL,
        "Overlays",
        ("help-popover", "dialog", "drawer", "popover", "server-dialog"),
        legacy_anchor="overlays",
    ),
    Family(
        COMPONENTS_LEVEL,
        "Theme controls",
        ("mode-toggle", "theme-builder-widget"),
        legacy_anchor="theming",
    ),
    Family(
        COMPOSITIONS,
        "Actions and filters",
        (
            "action-links",
            "button-group",
            "action-bar",
            "bulk-selection",
            "form-actions",
            "filter-form",
            "owned-actions",
        ),
        scope="Controls",
    ),
    Family(
        COMPOSITIONS,
        "Editing numbers",
        ("counter-adjustment",),
        scope="Controls",
    ),
    Family(
        COMPOSITIONS,
        "Headers and steps",
        ("page-header", "model-header", "flow-progress"),
        scope="Summaries",
    ),
    Family(
        COMPOSITIONS,
        "Roster and campaign totals",
        ("gang-figures", "roster-summary", "wealth", "campaign-figures"),
        scope="Summaries",
    ),
    Family(
        COMPOSITIONS,
        "Ratings and payments",
        ("payment-figures", "rating-baseline", "rating-receipt"),
        scope="Summaries",
    ),
    Family(
        COMPOSITIONS,
        "Details and results",
        ("detail-list", "card-choice", "choice-slots", "roll-result"),
        scope="Summaries",
    ),
    Family(
        COMPOSITIONS,
        "Actions and reviews",
        ("activity-card", "activities-square", "action-facts"),
        scope="Panels",
    ),
    Family(
        COMPOSITIONS,
        "Gang roster cards",
        ("model-card", "campaign-block"),
        scope="Panels",
    ),
    Family(COMPOSITIONS, "Equipment", ("owned-lines", "stash"), scope="Panels"),
    Family(
        COMPOSITIONS,
        "Campaign overview",
        ("post-cycle-summary", "campaign-gangs", "campaign-assets"),
        scope="Panels",
    ),
    Family(
        COMPOSITIONS,
        "Site header and footer",
        ("site-nav", "site-footer"),
        scope="Panels",
        legacy_anchor="site-chrome",
    ),
    Family(
        PATTERNS,
        "Find and select",
        ("collection-picker", "profile-picker", "record-table", "pick-list"),
    ),
    Family(PATTERNS, "Confirm changes", ("hire-dialog", "owned-dialog", "picture-box")),
    Family(
        PATTERNS,
        "Resolve choices",
        ("choice-offer", "choice-picks", "arrival-block", "roll-table"),
    ),
    Family(
        PAGES,
        "Page layouts",
        ("form-page", "view-dashboard", "view-gang-sheet", "view-campaign-sheet"),
        legacy_anchor="views",
    ),
    Family(
        PAGES,
        "Cotton reference screens",
        ("view-model-edit", "view-fighter-hire", "view-create-gang"),
    ),
    Family(PAGES, "Print", ("print-sheet",), legacy_anchor="print"),
)
LEVELS = tuple(dict.fromkeys(family.level for family in FAMILIES))
FAMILY_BY_SLUG = {slug: family for family in FAMILIES for slug in family.slugs}


def _by_slug() -> dict[str, Component]:
    return _index(
        [
            Component(
                slug="button",
                tag="c-ui.button",
                template="button.html",
                react_adapters=("Button", "ButtonLink"),
                summary=(
                    "The standard action control: a <button>, or an <a> when href "
                    "is set."
                ),
                notes=(
                    "Set href to navigate. Omit it and you get a <button "
                    'type="button">; pass type="submit" when it submits a form. '
                    "There is no disabled prop. A plain disabled attribute disables "
                    "the button, but a link has no disabled state and stays "
                    "clickable. A computed off-state goes in :attrs as "
                    "{'disabled': True} or {}; disabled=\"False\" is still "
                    "disabled. A control "
                    "that submits, fetches over htmx or navigates shows a spinner "
                    "and blocks a second click until the work ends, from "
                    'n26/core/static/n26/busy.js. data-busy="off" on the control or '
                    'its form opts out; a plain link opts in with data-busy="link". '
                    "Inside a data-busy-replaces container, a link takes the "
                    "container's appearance and replaces the selected content with "
                    "its data-busy-wait template."
                ),
            ),
            Component(
                slug="share",
                tag="c-n26.share",
                template="n26/share.html",
                react_adapters=("Share",),
                react_note=(
                    "Share keeps a real link in the page header and announces a successful copy "
                    "without moving the title. Use the same component in React and Cotton."
                ),
                summary=(
                    "A share control that opens the device's share sheet, or copies "
                    "the link."
                ),
                notes=(
                    "Without JavaScript, Share follows the link. With JavaScript it "
                    "opens the device’s share sheet or copies the link. Cancelling "
                    "the share sheet does nothing. If copying fails, Share selects "
                    "the link in a dialog when it points to the current origin and "
                    "path. Other links still open their destination. The compact "
                    "control is 20px tall so it fits beside breadcrumbs."
                ),
            ),
            Component(
                slug="dropdown",
                tag="c-ui.dropdown",
                template="dropdown/index.html",
                react_adapters=(
                    "MenuButton",
                    "MenuAction",
                    "MenuGroup",
                    "MenuLink",
                    "MenuSeparator",
                    "MenuSubmit",
                ),
                summary=("A menu of actions opened from a trigger."),
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "Pass either a trigger slot or trigger_text; with neither, the "
                    'component renders a visible error. Set strategy="fixed" where '
                    "the menu sits inside a scrolling ancestor that would clip it, "
                    "and load n26/menu-position.js on the page shell or opening "
                    'that menu throws. Set overflow="hidden" when the panel\'s own '
                    "content scrolls, because two nested overflow-y-auto boxes "
                    "break touch scrolling on a phone. :collapsible renders the "
                    "items inline below the md breakpoint instead of as a popover. "
                    "class is not declared, so a caller class lands in attrs and "
                    "the positioning wrapper loses it."
                ),
                parts=(
                    Part(
                        "c-ui.dropdown.item",
                        "dropdown/item.html",
                        (
                            "An action in the menu: an <a> when href is set, "
                            "otherwise a <button>."
                        ),
                    ),
                    Part(
                        "c-ui.dropdown.group",
                        "dropdown/group.html",
                        "A labelled cluster of items in the menu.",
                    ),
                    Part(
                        "c-ui.dropdown.separator",
                        "dropdown/separator.html",
                        "A dividing rule between items.",
                    ),
                ),
            ),
            Component(
                slug="action-menu",
                tag="c-n26.action-menu",
                template="n26/action_menu.html",
                react_adapters=("ActionMenu",),
                summary="A button that opens a menu of links.",
                notes=(
                    "Every item is a link. Pass Action links, or the list that "
                    "{% link_actions %} builds from label and address pairs; an "
                    "Action that submits raises. Items are drawn in the order "
                    "given, and one with no address is left out. When no item is "
                    "left, nothing is drawn. A separator is drawn only above an "
                    "item that sets one, so each caller places them. label names "
                    "the button and is its tooltip. The page draws the same "
                    "button until React mounts, so nothing moves. :scriptless "
                    "adds the links as a plain list for users without "
                    "JavaScript. The component is one outer element, so "
                    "it can sit in a button group. Use c-ui.dropdown for a menu "
                    "with buttons, groups or htmx items."
                ),
            ),
            Component(
                slug="composer",
                tag="c-ui.composer",
                template="composer.html",
                summary=(
                    "A chat-style box: an auto-growing textarea with a row of actions."
                ),
                needs=(ALPINE,),
                notes=(
                    "There is no default slot; the initial text is the value prop. "
                    "The leading and trailing slots hold the action controls, and "
                    "that line renders only when at least one is filled. The shell "
                    "carries the focus ring through focus-within, so focusing "
                    "anything inside rings the whole box. The textarea grows to "
                    "320px and then scrolls."
                ),
            ),
            Component(
                slug="field",
                tag="c-ui.field",
                template="field.html",
                react_adapters=("Field", "FieldDescription"),
                summary=(
                    "The label, description and error scaffold the other form "
                    "components are built on."
                ),
                notes=(
                    "Use it directly to wrap a control the kit does not ship. "
                    "Errors render through c-ui.error, so error, form and name must "
                    "all be set, and the error string's own content is ignored. "
                    'variant="toggle" stacks the label and description on the left '
                    "with the control pushed right."
                ),
            ),
            Component(
                slug="input",
                tag="c-ui.input",
                template="input/index.html",
                react_adapters=("Input",),
                summary="A text input, with optional leading and trailing addons.",
                notes=(
                    "left_addon and right_addon are positioned absolutely and take "
                    "pointer-events-none, so they hold icons, units and currency "
                    "marks rather than controls. Everything not named in c-vars "
                    "passes through to the <input>, so type, size, placeholder and "
                    "disabled all work on the outer tag."
                ),
            ),
            Component(
                slug="textarea",
                tag="c-ui.textarea",
                template="textarea/index.html",
                react_adapters=("Textarea",),
                summary="A multi-line text input, at a fixed height or auto-growing.",
                notes=(
                    "size sets the padding and type size; height is a separate "
                    "scale setting a fixed height, from h-16 at xs to h-80 at 2xl. "
                    ":autoresize turns that height into a floor and needs Alpine. "
                    ':resizable="False" removes the drag handle.'
                ),
            ),
            Component(
                slug="select",
                tag="c-ui.select",
                template="select/index.html",
                react_adapters=("NativeSelect",),
                summary="A list of options: the native <select>, or a styled listbox.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    'variant="native" is the default, needs no JavaScript and gets '
                    'the platform picker. variant="listbox" routes to c-ui.menu, '
                    "and the slot must then hold c-ui.menu.item rather than "
                    "c-ui.select.option. A native multiple select marks its chosen "
                    "options with option:checked, because the kit's filled-option "
                    "style hides which are selected."
                ),
                parts=(
                    Part(
                        "c-ui.select.native",
                        "select/native.html",
                        (
                            "The plain <select>, usable on its own; put option or "
                            "optgroup elements in its slot."
                        ),
                    ),
                    Part(
                        "c-ui.select.option",
                        "select/option.html",
                        "An <option> for the native variant.",
                    ),
                ),
            ),
            Component(
                slug="menu",
                tag="c-ui.menu",
                template="menu/index.html",
                summary=(
                    "A searchable listbox with descriptions, groups and keyboard "
                    "navigation."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Use it directly where you need search or per-option "
                    'descriptions; c-ui.select variant="listbox" renders this same '
                    "component. Usually you write only the items, because the "
                    "trigger and content wrappers render themselves when those "
                    "slots are omitted. It submits through a hidden input and "
                    "dispatches select-change with {value, label}."
                ),
                parts=(
                    Part(
                        "c-ui.menu.item",
                        "menu/item.html",
                        (
                            "An option in the panel, carrying its value, label, "
                            "description and group."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-ui.menu.trigger",
                        "menu/trigger.html",
                        (
                            "The closed-state button. Rendered automatically when "
                            "the slot is omitted."
                        ),
                    ),
                    Part(
                        "c-ui.menu.content",
                        "menu/content.html",
                        (
                            "The popover panel holding the options. Rendered "
                            "automatically when the slot is omitted."
                        ),
                    ),
                    Part(
                        "c-ui.menu.group",
                        "menu/group.html",
                        "A labelled cluster of options in the panel.",
                    ),
                    Part(
                        "c-ui.menu.search",
                        "menu/search.html",
                        (
                            "A sticky filter box at the top of the panel, focused "
                            "when the menu opens."
                        ),
                    ),
                ),
            ),
            Component(
                slug="combobox",
                tag="c-ui.combobox",
                template="combobox/index.html",
                summary=(
                    "Multi-select entry, showing each chosen value as a removable tag."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Options come from the :options prop rather than a slot. "
                    ":writable lets the user enter values that were not in the "
                    "list, and :searchable adds a filter box. It submits through a "
                    "hidden <select multiple>. Alpine builds the whole control, so "
                    "use c-n26.filter-select where a picker has to work with "
                    "scripting off."
                ),
            ),
            Component(
                slug="checkbox",
                tag="c-ui.checkbox.group",
                template="checkbox/group/index.html",
                react_alternatives=("Checkbox", "ChoiceInput"),
                react_note="Checkbox renders a native input. Group the controls in a fieldset and give each one a label. Use CheckboxCard for an interactive card.",
                summary=(
                    "A multiple-choice group, as a stacked list, a segmented "
                    "control or cards."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "c-ui.checkbox works only inside the group: it reads its state "
                    "and its styling from the group's Alpine scope. Set the "
                    "initially ticked boxes on the group with :values, not on each "
                    "box with :checked."
                ),
                parts=(
                    Part(
                        "c-ui.checkbox",
                        "checkbox/index.html",
                        "A checkbox and its label. Must sit inside c-ui.checkbox.group.",
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="radio",
                tag="c-ui.radio.group",
                template="radio/group/index.html",
                react_adapters=("RadioGroup",),
                react_note="RadioGroup lays out native controls. Use RadioOption for a list or RadioCards for a card grid. The segmented and pill examples use Cotton.",
                summary=(
                    "A single-choice group, as a stacked list, a segmented control, "
                    "pills or cards."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "In React forms, use RadioOption for a stacked list and "
                    "RadioCards with RadioCard for a card grid. Use "
                    "c-ui.radio.group with c-ui.radio for the segmented and pill "
                    "examples. Set their selected value with :value on the group."
                ),
                parts=(
                    Part(
                        "c-ui.radio",
                        "radio/index.html",
                        "A radio and its label. Must sit inside c-ui.radio.group.",
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="switch",
                tag="c-ui.switch",
                template="switch/index.html",
                react_adapters=("Switch",),
                summary=(
                    "An on/off toggle, standalone or as a settings line with the "
                    "label on the left."
                ),
                notes=(
                    ":inline uses the field's toggle variant: the label sits left "
                    "and the switch is pushed to the far right of a full-width "
                    "line. For a toggle sized to its own label, as a toolbar needs, "
                    "use c-n26.toggle."
                ),
            ),
            Component(
                slug="range",
                tag="c-ui.range",
                template="range/index.html",
                summary=(
                    "A slider over a numeric range, with the live value beside or "
                    "below the track."
                ),
                needs=(ALPINE,),
                notes=(
                    "value is the starting position, which the wrapper passes to "
                    "the implementation as initial. The value is bound with "
                    "x-modelable, which carries a drag out to the caller but does "
                    "not take a programmatic change back in. Use c-n26.range-slider "
                    "where code outside the slider has to move the thumb."
                ),
            ),
            Component(
                slug="datepicker",
                tag="c-ui.datepicker",
                template="datepicker/index.html",
                react_alternatives=("DateInput",),
                react_note="Use DateInput for a single date with a native picker and a clear button. It does not support ranges or multiple dates.",
                summary=(
                    "A date field that opens a calendar: one date, a range, or several."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "It wraps c-ui.calendar in a popover and owns form submission "
                    "and value_format. In range mode it submits name['from'] and "
                    "name['to'] unless fromName and toName are given."
                ),
            ),
            Component(
                slug="calendar",
                tag="c-ui.calendar",
                template="calendar.html",
                summary="The month grid on its own, with day, month and year views.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Usable inline, not only inside the datepicker. Hidden inputs, "
                    "and so form submission, appear only once name (or fromName and "
                    "toName) is passed; the datepicker wrapper otherwise owns "
                    "serialising. It is x-modelable, so x-model works on it, and it "
                    "also emits a change event."
                ),
            ),
            Component(
                slug="label",
                tag="c-ui.label",
                template="label.html",
                summary="The caption for a control, with an optional badge beside it.",
                notes=(
                    'The slot is the caption, not the control. Set for="<control-id>" '
                    "to associate the label with its control. A control placed in "
                    "the slot sits on the caption line beside the badge."
                ),
            ),
            Component(
                slug="description",
                tag="c-ui.description",
                template="description.html",
                summary="Muted helper text under a label or heading.",
                notes=(
                    "It declares no props of its own. class merges with the muted "
                    "defaults through attrs rather than replacing them."
                ),
            ),
            Component(
                slug="error",
                tag="c-ui.error",
                template="error.html",
                react_adapters=("FieldErrors",),
                react_alternatives=("FieldErrorSummary",),
                react_note=(
                    "Show FieldErrors beside the control. After a failed save, "
                    "focus FieldErrorSummary and pass messages in reading order. "
                    "An empty list directs the player to the highlighted fields."
                ),
                summary="Validation messages for a field or the whole form.",
                notes=(
                    "Show errors where the player can correct them. Use a summary "
                    "for messages about the whole form or a hidden field. "
                    "In Cotton, the component uses message first, then the named "
                    'field’s errors, then the slot. Use name="__all__" for form '
                    "errors. With no message, errors or slot it renders nothing."
                ),
            ),
            Component(
                slug="card",
                tag="c-ui.card",
                template="card.html",
                react_adapters=("Card",),
                summary="A surface panel, with an optional header band above its body.",
                notes=(
                    "Setting title, subheading or the header slot switches it to "
                    'the two-part layout with a divider. Use padding="none" for '
                    "flush content such as a table or an accordion. "
                    'variant="outline" drops the fill and shadow for a panel that '
                    "sits flat on the page background."
                ),
            ),
            Component(
                slug="bevelled-card",
                tag="c-n26.bevelled-card",
                template="n26/bevelled_card.html",
                react_adapters=("BevelledCard",),
                summary="A compact striped header and a plain body with a larger cut at the bottom right.",
                notes="Use the header for the title and an optional action. Keep longer text and controls in the body.",
            ),
            Component(
                slug="table",
                tag="c-ui.table",
                template="table.html",
                react_adapters=("Table",),
                summary="Styling and horizontal overflow for a plain HTML table.",
                notes=(
                    "Write ordinary thead, tbody, tr, th and td inside; the "
                    "component styles its descendants. There is no JavaScript, no "
                    "sorting and no pagination, so compose it with c-ui.pagination. "
                    "Because the styling reaches cells by descendant selector, a "
                    "class on a cell cannot win against it."
                ),
            ),
            Component(
                slug="badge",
                tag="c-ui.badge",
                template="badge.html",
                react_adapters=("Badge", "BadgeLink", "StagedBadge"),
                summary="A compact pill for a status, category or count.",
                notes=(
                    "pill and solid are both values of variant, so they cannot be "
                    'combined. inset takes edge names (inset="top bottom") and '
                    "pulls the pill tight against surrounding text with a negative "
                    "margin on those edges. Setting href renders it as a link."
                ),
            ),
            Component(
                slug="avatar",
                tag="c-ui.avatar",
                template="avatar/index.html",
                summary=(
                    "A user image, falling back to initials and then to a silhouette."
                ),
                needs=(ALPINE,),
                notes=(
                    "It falls back in that order: src, then initials, then the "
                    'silhouette. color="auto" hashes the initials so one person '
                    "always draws the same colour. Only the inner span is clipped "
                    "to the circle, so content in the default slot, which is where "
                    "a status dot goes, is not cut off."
                ),
                parts=(
                    Part(
                        "c-ui.avatar.group",
                        "avatar/group.html",
                        "Overlaps a run of avatars, each with a ring around it.",
                    ),
                ),
            ),
            Component(
                slug="progress",
                tag="c-ui.progress",
                template="progress.html",
                summary="A determinate progress bar.",
                notes=(
                    "No JavaScript: :value is rendered server-side. bar_class "
                    "replaces the bar colour outright where the palette in color "
                    "has nothing suitable."
                ),
            ),
            Component(
                slug="spinner",
                tag="c-ui.spinner",
                template="spinner.html",
                react_adapters=("Spinner",),
                summary="An indeterminate loading spinner.",
                notes=(
                    'color="current" takes the surrounding text colour, which is '
                    "what a spinner inside a button needs."
                ),
            ),
            Component(
                slug="alert",
                tag="c-ui.alert",
                template="alert.html",
                react_adapters=("Alert", "Callout"),
                summary="An inline message box for status, feedback or errors.",
                needs=(ALPINE,),
                notes=(
                    "variant sets the tone and its icon together; appearance picks "
                    "soft, solid or outline. Alpine is needed only for "
                    ":dismissible, so a static alert is plain markup. Pass "
                    ':icon="False" to drop the icon.'
                ),
            ),
            Component(
                slug="toast",
                tag="c-ui.toast.container",
                template="toast/container.html",
                summary=(
                    "Transient notifications, raised from anywhere by a window event."
                ),
                needs=(ALPINE,),
                notes=(
                    "There is no c-ui.toast: drop this container once in your base "
                    "layout. It registers the $store.toasts Alpine store and "
                    "renders a stack in each corner. Raise one with "
                    "$dispatch('toast', {variant, title, message}); anything passed "
                    "there overrides the container's props for that toast, and "
                    'duration="0" makes it stay until it is dismissed.'
                ),
            ),
            Component(
                slug="tooltip",
                tag="c-ui.tooltip",
                template="tooltip.html",
                react_adapters=("Tooltip",),
                summary="A small label shown on hover or focus.",
                needs=(ALPINE,),
                notes=(
                    "The default slot is the trigger and content is the bubble. It "
                    "teleports to <body> and positions in document coordinates, so "
                    "overflow on an ancestor cannot clip it, and it flips when it "
                    "does not fit. :delay is a hover-intent open delay in "
                    "milliseconds. Each tooltip is its own Alpine component, so use "
                    "a title attribute where a page draws hundreds of the same "
                    "cell."
                ),
            ),
            Component(
                slug="navbar",
                tag="c-ui.navbar",
                template="navbar/index.html",
                summary=(
                    "A responsive top bar with a brand, links, actions and a mobile "
                    "menu."
                ),
                needs=(ALPINE, COLLAPSE),
                notes=(
                    "The default slot and actions are copied into the mobile menu, "
                    "so write them once; the mobile slot holds content only that "
                    "menu shows. variant styles the desktop items alone. :drawer "
                    "opens the mobile menu as a slide-over rather than an inline "
                    "collapse, which also needs the Alpine focus plugin."
                ),
                parts=(
                    Part(
                        "c-ui.navbar.item",
                        "navbar/item.html",
                        (
                            "A link in the bar, styled by the navbar's variant "
                            "through descendant selectors."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="nav",
                tag="c-ui.nav",
                template="nav/index.html",
                summary="A horizontal strip of underline tabs linking to other pages.",
                notes=(
                    "These are real links rather than in-page state: use c-ui.tabs "
                    "to switch panels already on the page. Items are structural, "
                    "and the container styles them by descendant selector keyed on "
                    "the .is-current marker."
                ),
                parts=(
                    Part(
                        "c-ui.nav.item",
                        "nav/item.html",
                        "A tab link, marked by :current and carrying an optional badge.",
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="navlist",
                tag="c-ui.navlist",
                template="navlist/index.html",
                summary=(
                    "A vertical sidebar navigation, with collapsible grouped sections."
                ),
                needs=(ALPINE, COLLAPSE),
                notes=(
                    ":persist_scroll restores the scroll position across page "
                    "loads, but only when the navlist is its own scroll container, "
                    "so give it a max height and overflow-y-auto. It restores only "
                    "after arriving from a link inside the same navlist, and keys "
                    'the stored position on scroll_key. variant="sidebar" draws an '
                    "accent rail instead of filled current items."
                ),
                parts=(
                    Part(
                        "c-ui.navlist.item",
                        "navlist/item.html",
                        (
                            "A sidebar link, marked by :current and carrying an "
                            "optional badge."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-ui.navlist.group",
                        "navlist/group.html",
                        "A headed section of items, optionally collapsible.",
                    ),
                ),
            ),
            Component(
                slug="breadcrumbs",
                tag="c-ui.breadcrumbs",
                template="breadcrumbs/index.html",
                react_adapters=("Breadcrumbs",),
                summary="A trail of links back up the hierarchy.",
                notes=(
                    'With no separator slot the "/" is drawn in CSS and needs no '
                    "JavaScript. Supply that slot and Alpine clones its content "
                    "between items, switching the CSS separator off so the two do "
                    "not double up."
                ),
                parts=(
                    Part(
                        "c-ui.breadcrumbs.item",
                        "breadcrumbs/item.html",
                        "A crumb in the trail: an <a>, or plain text when :current.",
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="pagination",
                tag="c-ui.pagination",
                template="pagination/index.html",
                react_adapters=("Pagination",),
                summary="Page links, generated from a Django Page or composed by hand.",
                notes=(
                    "Pass :page_obj and it renders the previous link, elided page "
                    "numbers and the next link by itself, with param naming the "
                    "query parameter it writes. The slot is used only when page_obj "
                    "is None, which is the escape hatch for cursor pagination and "
                    "other non-Page sources."
                ),
                parts=(
                    Part(
                        "c-ui.pagination.item",
                        "pagination/item.html",
                        "A numbered page link.",
                    ),
                    Part(
                        "c-ui.pagination.prev",
                        "pagination/prev.html",
                        "The previous-page chevron.",
                    ),
                    Part(
                        "c-ui.pagination.next",
                        "pagination/next.html",
                        "The next-page chevron.",
                    ),
                    Part(
                        "c-ui.pagination.ellipsis",
                        "pagination/ellipsis.html",
                        "The gap marker between elided page numbers.",
                    ),
                ),
            ),
            Component(
                slug="scrollspy",
                tag="c-ui.scrollspy",
                template="scrollspy.html",
                summary="Marks the navigation item for whichever section is on screen.",
                needs=(ALPINE,),
                notes=(
                    "Wrap the navigation, not the content. It tracks the ids in the "
                    'nav\'s own a[href^="#"] links, so the sections need only a '
                    "matching id anywhere in the layout, and [data-spy-section] "
                    "covers a section with no link. Pair it with spy= on c-ui.nav "
                    "or c-ui.navlist items. The scroll container is detected "
                    "automatically; root is a CSS-selector escape hatch for the "
                    "cases detection cannot resolve."
                ),
            ),
            Component(
                slug="tabs",
                tag="c-ui.tabs",
                template="tabs/index.html",
                react_adapters=("Tabs",),
                react_note=(
                    "Use the inset variant for short panels within a card. Pass "
                    "links and menus as actions to keep them beside the tabs and "
                    "outside the panel selection and arrow-key order. Use sections "
                    "for up to five short page tabs. Set showAllPanels to show all "
                    "panels without the strip when there is space for columns."
                ),
                summary=(
                    "In-page panels, with a tab bar generated from the panels "
                    "themselves."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Write only the panels: each registers itself and its name "
                    "becomes its button label. The first panel is open unless "
                    ":default_tab names another exactly, and a name matching "
                    "nothing leaves every panel hidden once Alpine runs. param "
                    "copies the open tab into the query string, so nested strips on "
                    "one page must leave it empty. The default variant draws "
                    "through c-n26.tab-strip: below the sm breakpoint, more tabs "
                    "than :narrow_tabs collapse to the open one plus a "
                    "quick-switcher. :narrow_tabs is 2 unless you set it; set 3 "
                    "where three short tabs are the page's main choice, as on the "
                    "home page. The segmented variant keeps the kit's single "
                    "strip, which .n26-card-tabs in app.css selects by position, so "
                    "nothing may wrap it."
                ),
                parts=(
                    Part(
                        "c-ui.tabs.tab",
                        "tabs/tab.html",
                        (
                            "A panel. name is both its identity and its label on "
                            "the strip."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="accordion",
                tag="c-ui.accordion",
                template="accordion/index.html",
                summary="Stacked expandable sections, one open at a time or several.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    'type="single" allows one open section; any other value allows '
                    "several. Sections are flush, so put padding on the item and "
                    "compose insets at the call site."
                ),
                parts=(
                    Part(
                        "c-ui.accordion.item",
                        "accordion/item.html",
                        "An expandable section. Must sit inside c-ui.accordion.",
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="collapse",
                tag="c-ui.collapse",
                template="collapse.html",
                summary="A single show and hide toggle with an animated body.",
                needs=(ALPINE, COLLAPSE),
                notes=(
                    "Use it for one disclosure and c-ui.accordion for a set of "
                    "them. trigger_text or the trigger slot draws the control, and "
                    ":expanded starts it open."
                ),
            ),
            Component(
                slug="help-popover",
                tag="c-n26.help-popover",
                template="n26/help_popover.html",
                react_adapters=("HelpPopover",),
                summary="A question-mark button that opens an explanation on click.",
                notes=(
                    "Use for optional context beside a heading or label. "
                    "Keep the next action and required instructions visible on the page. "
                    "The help React island opens on click, keyboard activation or touch; "
                    "a second click, Escape or outside interaction closes it. "
                    "Use c-n26.section's help_text and help_label for section headings. "
                    "In React-owned content, use the HelpPopover adapter."
                ),
            ),
            Component(
                slug="dialog",
                tag="c-ui.dialog",
                template="dialog/index.html",
                summary="A centred modal with header, body and footer slots.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    "It teleports the overlay to <body>, and a close button "
                    "always renders. Note the spelling: :dismissable here, but "
                    ":dismissible on c-ui.drawer. Its open state is client "
                    "state, so use c-n26.dialog where the open state comes from "
                    "the server."
                ),
                parts=(
                    Part(
                        "c-ui.dialog.title",
                        "dialog/title.html",
                        "The accessible title. Must sit inside the dialog.",
                    ),
                    Part(
                        "c-ui.dialog.description",
                        "dialog/description.html",
                        "The accessible description for the dialog.",
                    ),
                ),
            ),
            Component(
                slug="drawer",
                tag="c-ui.drawer",
                template="drawer.html",
                summary="A panel that slides in from any edge of the window.",
                needs=(ALPINE, FOCUS),
                notes=(
                    "The default slot is the trigger and content is the body. The "
                    "root is display:contents, so the trigger sits in your layout "
                    "as though the drawer were not there; open it with "
                    '@click="drawerOpen = true", or drive the open state from a '
                    "parent with x-model, which x-modelable exposes. It traps focus "
                    "and locks page scroll while open, so it needs the Alpine focus "
                    "plugin."
                ),
            ),
            Component(
                slug="popover",
                tag="c-ui.popover",
                template="popover.html",
                summary="A floating panel on click or hover, holding any content.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    'open_on="hover" honours open_delay and close_delay so a quick '
                    "pass does not open it. trigger_text renders a button with its "
                    "expanded state, panel connection and keyboard focus handling. "
                    "Use the trigger slot when the caller owns the trigger. Unlike "
                    "c-ui.tooltip, the panel can hold interactive content. class "
                    "styles the panel, not the root."
                ),
            ),
            Component(
                slug="mode-toggle",
                tag="c-ui.mode-toggle",
                template="mode_toggle/index.html",
                react_alternatives=("ThemeChoice",),
                react_note="ThemeChoice presents the colour scheme choices as a field.",
                summary=(
                    "A control for switching between light, dark and system colour "
                    "schemes."
                ),
                needs=(ALPINE,),
                notes=(
                    "Pair it with c-ui.mode-toggle.head in <head>, with the same "
                    "storage_key and default, or the page paints the wrong theme "
                    "before Alpine boots. It sets the dark class on <html>, stores "
                    "the choice, follows the OS in system mode and syncs across "
                    'tabs. variant="headless" hands the scope to the call site so '
                    "it can draw its own control. The account menu's theme "
                    "choice is drawn by the account-menu island instead, under "
                    "the same storage_key as the head script."
                ),
                parts=(
                    Part(
                        "c-ui.mode-toggle.head",
                        "mode_toggle/head.html",
                        (
                            "The blocking <head> script that applies the stored "
                            "scheme before first paint."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="theme-builder-widget",
                tag="c-ui.theme-builder-widget",
                template="theme_builder_widget.html",
                summary=(
                    "A floating development tool for editing theme tokens live, "
                    "with CSS export."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Drop it once on a page. It writes the tokens onto <html>, so "
                    "the page you are looking at is the preview and stays "
                    "scrollable and interactive. The working theme is saved to "
                    "localStorage under storage_key unless :persist is off; to keep "
                    "a theme, copy the :root and .dark block it generates into your "
                    "own stylesheet. It is mounted on every page of this gallery, "
                    "at the bottom right."
                ),
            ),
            Component(
                slug="icon",
                tag="c-n26.icon",
                template="n26/icon.html",
                react_adapters=("Icon",),
                summary="A Lucide or brand icon, inlined as SVG.",
                notes=(
                    "name is required, and must be a canonical Lucide name or "
                    "github, discord or patreon; an unknown name raises and the "
                    "page does not render. There is no colour prop: a line drawing "
                    "takes currentColor and its size comes from a class, while the "
                    "brand marks are filled and ignore stroke_width. Raise "
                    "stroke_width as the rendered size falls, since an icon at "
                    "size-3 needs 2 or more. Pass label where the icon carries "
                    "meaning that no adjacent text does."
                ),
            ),
            Component(
                slug="search-bar",
                tag="c-n26.search-bar",
                template="n26/search_bar.html",
                react_adapters=("SearchBar",),
                summary="Filter the current list as you type or submit a search across records.",
                notes=(
                    "In React, pass value and onChange for a live filter. Clearing "
                    "the field restores the list and keeps focus in the field. "
                    "For a submitted search, put SearchBar and a submit button in a "
                    "form. Pass name and the initial value to SearchBar. "
                    "In Cotton, the default is a GET form. Use :live with a parent "
                    "Alpine model for a filter and :nested inside an existing form. "
                    "Give each named search on a page a different name."
                ),
            ),
            Component(
                slug="filter-menu",
                tag="c-n26.filter-menu",
                template="n26/filter_menu.html",
                react_adapters=("FilterMenu", "SelectionLinks"),
                summary=(
                    "A dropdown of checkboxes that applies a named set of values."
                ),
                needs=(ALPINE,),
                notes=(
                    "Use this menu to apply several choices together. Cancel restores "
                    "the choices from when the menu opened. Escape keeps the draft. "
                    "Apply filters updates the count and calls onApply in React. "
                    "In Cotton, listen for the bubbling filter-apply event with "
                    "name and values. Use the same name for filter-reset. Ticked "
                    "values post under name even when the menu is closed. With "
                    ":select_all, an empty :selected starts with every option ticked."
                ),
            ),
            Component(
                slug="range-menu",
                tag="c-n26.range-menu",
                template="n26/range_menu.html",
                react_adapters=("RangeMenu",),
                summary=("A dropdown holding a slider that sets a bound on a number."),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "model, model_min and model_max are Alpine names in an "
                    "ancestor scope, not numbers. Pass model_min and model_max "
                    "together for a two-thumb range; if either is empty the "
                    "single-thumb path runs. The list updates as the user drags. "
                    "The trigger states the bound rather than the label, "
                    "and at_min_label and at_max_label replace the figure at "
                    "either end where the number alone is not clear."
                ),
                parts=(
                    Part(
                        "c-n26.range-slider",
                        "n26/range_slider.html",
                        (
                            "The one or two native range inputs overlaid on a "
                            "shared track, used instead of c-ui.range because its "
                            "thumb has to be movable from outside."
                        ),
                    ),
                ),
            ),
            Component(
                slug="section-nav",
                tag="c-n26.section-nav",
                template="n26/section_nav.html",
                react_adapters=("SectionNav",),
                summary="Links to visible sections of a long page.",
                notes=(
                    "Use up to five short names in reading order. Give each destination "
                    "a matching id and tabindex=-1 so focus can follow the link. "
                    "The bar stays below the site navigation while its page is in view. "
                    "The current link tracks the visible section and respects an explicit "
                    "destination when two sections share a row. Use TabLinks for "
                    "separate pages and Tabs when only one panel should be visible."
                ),
                react_note=(
                    "Pass label and items to SectionNav. Each item has an id and a label. "
                    "Wrap the bar and its sections in n26-section-page so the measured bar "
                    "height sets the scroll offset. Cotton can mount the same component "
                    "from a nav dictionary or show static links during initial rendering."
                ),
            ),
            Component(
                slug="tab-links",
                tag="c-n26.tab-links",
                template="n26/tab_links.html",
                react_adapters=("TabLinks",),
                summary="A tab strip whose tabs are links to whole pages.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Use it where the server renders the choice, so it is a URL, "
                    "linkable and in the history; c-ui.tabs is the one that "
                    "switches panels already on the page. Every tab in :tabs needs "
                    "label, href and current, and exactly one must be current. The "
                    "linked pages must be side-effect-free GETs, because speculate "
                    "lets the browser fetch them before anyone clicks. Do not put a "
                    "count on a tab: only the current tab's contents have been "
                    "built. Set :htmx only on a page that hosts every id the "
                    "response swaps out of band. Below the sm breakpoint, more tabs "
                    "than :narrow_tabs collapse to the current one plus a "
                    "quick-switcher. :narrow_tabs is 2 unless you set it; set 3 "
                    "where three short tabs are the page's main choice, as on the "
                    "hire screen."
                ),
            ),
            Component(
                slug="tab-strip",
                tag="c-n26.tab-strip",
                template="n26/tab_strip.html",
                summary="The two-copy skeleton that keeps a tab strip from wrapping.",
                notes=(
                    "Fill the full and narrow slots with the same tabs drawn two "
                    "ways. Both stay in the HTML, and sm:flex and sm:hidden pick "
                    "which shows, so the split follows the window rather than the "
                    "width of this box. Give every slotted tab a border-b-2: the "
                    "rule under the strip is the tabs' own bottom borders plus a "
                    "trailing spacer, so a tab without one leaves a gap in the "
                    "line. There is no single root element, so put the landmark "
                    "around this component and adjust each copy with full_class or "
                    "narrow_class."
                ),
            ),
            Component(
                slug="deferred",
                tag="c-n26.deferred",
                template="n26/deferred.html",
                summary=(
                    "A fragment fetched from a URL and injected when it is first "
                    "needed."
                ),
                needs=(ALPINE,),
                notes=(
                    "The fetch runs on this component's init, so placement chooses "
                    "the moment: dropped straight on the page it fetches on load, "
                    "and inside a <template x-if> it fetches when that template "
                    "first instantiates. url must be a side-effect-free GET "
                    "returning a trusted HTML fragment with no doctype and no "
                    "shell, because the response is injected with x-html. With "
                    "follows set, a change of address fetches again, the drawn "
                    "fragment stays up until the new one lands, and a late response "
                    "for an older address is dropped. Nothing is cached here; cache "
                    "headers on the fragment are what make a reopened disclosure "
                    "instant."
                ),
            ),
            Component(
                slug="collection-picker",
                tag="c-n26.collection-picker",
                template="n26/collection_picker/index.html",
                react_alternatives=("CatalogueFrame",),
                react_note="CatalogueFrame handles filtering and groups in Hire and Equip.",
                summary=(
                    "A long categorised list of priced lines, filtered in the page "
                    "and acted on inline."
                ),
                needs=(ALPINE, KIT_JS, COLLAPSE),
                notes=(
                    "Nest section, category and item children; they register with "
                    "this Alpine scope on init, and the counts and each group's "
                    "visibility follow from that. Put the filter controls in the "
                    "filters slot and name the filter menu category, so "
                    "filter-apply and filter-reset match. Every control that "
                    "narrows the list sits in one sticky box, which reads "
                    "--n26-sticky-top from the page; without that variable the bar "
                    "sits under the nav. Lowering the trade-points cap treats the "
                    "picker as a trading post and hides the Exclusive lines, which "
                    "are equipment-list only."
                ),
                parts=(
                    Part(
                        "c-n26.collection-picker.section",
                        "n26/collection_picker/section.html",
                        (
                            "A named band of the list, hidden when nothing inside "
                            "it matches the filter."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-n26.collection-picker.category",
                        "n26/collection_picker/category.html",
                        (
                            "A named group of items inside a section; its "
                            "disclosure opens and closes with the search."
                        ),
                    ),
                    Part(
                        "c-n26.collection-picker.item",
                        "n26/collection_picker/item.html",
                        (
                            "A priced line: its name, price, rarity, notes and buy "
                            "controls."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="profile-picker",
                tag="c-n26.profile-picker",
                template="n26/profile_picker/index.html",
                react_alternatives=("HireCatalogue",),
                react_note="HireCatalogue supplies the fighter selection screen in the Hire workflow.",
                summary=(
                    "A collection picker preset for the profiles a gang can hire."
                ),
                needs=(ALPINE, KIT_JS, COLLAPSE, FOCUS),
                notes=(
                    "It forwards filters, the default slot and empty to "
                    "c-n26.collection-picker, and still needs that picker's "
                    "nested section and item children. tabs is forwarded "
                    "explicitly, because an empty value here would override the "
                    "picker and untab the list. tp_ceiling is neither declared "
                    "nor forwarded, so a call site cannot lower the fixed "
                    "trade-points cap of 99. limited on a profile shows a "
                    "composition limit; this picker does not enforce it."
                ),
                parts=(
                    Part(
                        "c-n26.profile-picker.row",
                        "n26/profile_picker/row.html",
                        (
                            "A hireable profile: its name, live price, option "
                            "groups and the Hire submit."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="server-dialog",
                tag="c-n26.dialog",
                template="n26/dialog.html",
                react_adapters=("Dialog",),
                react_note="Dialog uses a native modal. React manages opening and dismissal.",
                summary="A form in a dialog whose open state is decided by the server.",
                needs=(ALPINE,),
                notes=(
                    "Use it where the URL holds the open state: that is what makes "
                    "the panel linkable, survive a reload, and work with scripting "
                    "off. It renders a native <dialog open> in the flow of the "
                    "page, then promotes it with showModal() where Alpine is there "
                    "to call it, which brings the top layer, the backdrop, Escape "
                    "and a focus trap. Dismissing navigates to cancel_url rather "
                    "than hiding in place. Give every panel its own id, because the "
                    "open event matches on it and the heading id derives from it. "
                    "Put the CSRF token in the default slot."
                ),
            ),
            Component(
                slug="hire-dialog",
                tag="c-n26.hire-dialog",
                template="n26/hire_dialog.html",
                summary=(
                    "The hire form: what a model is called, and the price the gang "
                    "pays."
                ),
                needs=(ALPINE,),
                notes=(
                    "Render it only when the hire dialog should show, since it "
                    "always draws the dialog open. The profile and its options "
                    "go in :fields as hidden inputs, because they were chosen "
                    "on the listing that was clicked. price is what that "
                    "listing was configured to, not the advertised figure. "
                    ":rate_at_paid controls whether a price typed over the "
                    "quote also becomes the model's rating, and must be passed "
                    "back from the posted form so a redraw keeps it unticked. Put "
                    "the CSRF token in the default slot."
                ),
            ),
            Component(
                slug="owned-dialog",
                tag="c-n26.owned-dialog",
                template="n26/owned_dialog.html",
                summary=(
                    "A confirmation panel for an action on equipment a gang holds."
                ),
                needs=(ALPINE,),
                notes=(
                    "Pass the dict owned_dialog() builds as :dialog. One panel "
                    "covers selling, moving, refunding, removing, fitting an "
                    "accessory, detaching one and changing what a copy was bought "
                    "with; a kind this template does not name falls back to the "
                    "delete wording. Each wording adds what the page does not "
                    "show: the sale arithmetic, that a move is free, or the "
                    "amount refunded. Pass open, redrawn, htmx and id through "
                    "to c-n26.dialog. A page drawing one panel per weapon must pass "
                    "a distinct id, because the accessory field is named from it."
                ),
            ),
            Component(
                slug="owned-actions",
                tag="c-n26.owned-actions",
                template="n26/owned_actions.html",
                summary=(
                    "Sell, and the other actions available on one item a model holds."
                ),
                needs=("React",),
                notes=(
                    "Sell is shown directly and the rest sit behind dots and a chevron, "
                    "drawn from the :sell, :more and :add structures the view "
                    "builds, so an action added there appears here without a "
                    'template change. :add is drawn only when layout="menu". '
                    "Use size sm on a listing line and xs on a model card. "
                    "Set :htmx on a sheet that hosts the matching confirmation "
                    "and update panels."
                ),
            ),
            Component(
                slug="owned-lines",
                tag="c-n26.owned-lines",
                template="n26/owned_lines.html",
                summary=(
                    "The equip lines for what a model already holds, with parts, "
                    "rating and controls."
                ),
                notes=(
                    "It draws the inside of an equip line the way a model card "
                    "draws the same lines: the assignment, what it added to the "
                    "rating, and its parts indented under it. A weapon's own "
                    "profile is not one of those parts, and a rating of zero draws "
                    "nothing. Every control is a link, because this sits inside the "
                    "catalogue's form and HTML cannot nest forms. Accessorise links "
                    "to a dialog whose id is n26-accessorise-<copy id>, which the "
                    "page must already host. A part offers no move, because "
                    "Operation.move does not accept an assignment with a parent."
                ),
            ),
            Component(
                slug="toggle",
                tag="c-n26.toggle",
                template="n26/toggle.html",
                react_adapters=("Toggle",),
                summary="A switch with its label beside it, sized to its content.",
                notes=(
                    "Use it in a toolbar, where the kit switch does not fit: "
                    "c-ui.switch stacks its label above the control, and :inline "
                    "pushes the switch to the far right of a full-width line. The "
                    "wrapping <label> does the work: it toggles the hidden checkbox "
                    "with no extra JavaScript, and becomes the switch's accessible "
                    "name. change fires for every click, on the switch or the "
                    "text, so listen for change and read the checkbox's checked "
                    "state if another control must stay in step."
                ),
            ),
            Component(
                slug="link",
                tag="c-n26.link",
                template="n26/link.html",
                react_adapters=("Link",),
                summary="An inline text link, with tones and underline modes.",
                notes=(
                    "The kit has no link component, since c-ui.button "
                    'variant="text" is still a <button>. The other link-like '
                    "components here are built on this one. Set the colour with "
                    "tone rather than class, because two utilities of equal "
                    "specificity are settled by whichever order Tailwind emitted "
                    "them. Without href it renders a <span>, and tone and underline "
                    "do not apply. Pass markup through the leading and trailing "
                    "slots, which sit outside the underline."
                ),
            ),
            Component(
                slug="color-swatch",
                tag="c-n26.color-swatch",
                template="n26/color_swatch.html",
                react_adapters=("ColorSwatch",),
                summary="A colour as a small round mark.",
                notes=(
                    "color takes a theme token or a literal: a hex is fixed, while "
                    "a token resolves through var() and follows a theme change. The "
                    "colour goes on a style attribute, because Tailwind never emits "
                    "a class name built from a variable. A blank color draws "
                    "nothing rather than holding space, and an unknown token gives "
                    "a transparent disc rather than an error. It is hidden from "
                    "assistive tech unless label is set, and it is sized in em, so "
                    "one call works in a table cell and in a heading."
                ),
            ),
            Component(
                slug="color-name",
                tag="c-n26.color-name",
                template="n26/color_name.html",
                react_adapters=("ColorName",),
                summary="A name with a colour swatch after it.",
                notes=(
                    "Draws the name, then c-n26.color-tag. A blank color draws "
                    "the name alone. Use this inside an existing anchor so the "
                    "focus ring covers the name and the mark. A heading that "
                    "already has a page-header mark slot takes the swatch there."
                ),
                parts=(
                    Part(
                        "c-n26.color-tag",
                        "n26/color_tag.html",
                        (
                            "The trailing colour mark: a word joiner, then the "
                            "swatch, kept on the last word of the name."
                        ),
                    ),
                ),
            ),
            Component(
                slug="color-link",
                tag="c-n26.color-link",
                template="n26/color_link.html",
                summary="A text link with a colour swatch after it.",
                notes=(
                    "c-n26.link with a c-n26.color-tag in the trailing slot, "
                    "outside the underline; c-n26.flair-link is the sibling that "
                    "puts a badge in the same slot. label names the swatch for "
                    "assistive tech, not the link. Where the heading or cell "
                    "already has an anchor of its own, use c-n26.color-name "
                    "rather than wrapping a second link."
                ),
            ),
            Component(
                slug="flair-link",
                tag="c-n26.flair-link",
                template="n26/flair_link.html",
                react_adapters=("FlairName",),
                summary="Text with a small SVG badge after it, linked or not.",
                notes=(
                    "The words go on text and the default slot holds the badge as "
                    "sanitised SVG; an empty slot draws no wrapper. The badge sits "
                    "in the trailing slot, outside the underline, and is sized in "
                    "em on descendant svg, so one component works in a table cell "
                    "and in a heading with no size prop. Without :wrap the text and "
                    "badge are held on one line and centred on its cap height. "
                    ":wrap lets the words break and skips that alignment, the "
                    "tooltip and the accessible name. Leave label empty where the "
                    "text already carries the same wording."
                ),
                parts=(
                    Part(
                        "c-n26.flair.staff",
                        "n26/flair/staff.html",
                        (
                            "The staff badge artwork, from the platform's badge "
                            "registry, in a fixed palette."
                        ),
                    ),
                    Part(
                        "c-n26.flair.house",
                        "n26/flair/house.html",
                        (
                            "The Goliath house mark, drawn in currentColor so it "
                            "follows the surrounding text."
                        ),
                    ),
                    Part(
                        "c-n26.flair.gang-type",
                        "n26/flair/gang_type.html",
                        (
                            "A gang type's own stored artwork, sanitised on the way "
                            "out and drawing nothing when it is missing."
                        ),
                    ),
                ),
            ),
            Component(
                slug="user-link",
                tag="c-n26.user-link",
                template="n26/user_link.html",
                react_adapters=("UserLink",),
                summary="A person's username with the badge they hold.",
                notes=(
                    "Pass a User as user. The username is read here; the badge is "
                    "read off the person's profile, which returns the badge they "
                    "picked, or the highest-ranked one they qualify for "
                    "automatically. Deriving it from is_staff instead would miss "
                    "supporter tiers, granted badges and the person's own choice. A "
                    "lapsed supporter, an explicit opt-out, and anyone whose only "
                    "badge is opt-in and unpicked all draw the name alone. There is "
                    "no label prop, because the registry wording is both the "
                    "accessible name and the tooltip. Prefetch profile and "
                    "badge_grants where you draw many of these, or you get one "
                    "query per user."
                ),
            ),
            Component(
                slug="page-header",
                tag="c-n26.page-header",
                template="n26/page_header.html",
                react_adapters=("PageHeader",),
                react_alternatives=("PageFrame",),
                react_note=(
                    "PageHeader draws the heading, including the mark after the title. "
                    'PageFrame includes the header and page content. Set layout="edit" '
                    "for a single column of settings or related actions."
                ),
                summary=(
                    "A page title, with optional breadcrumb, lead text and controls."
                ),
                notes=(
                    "title and lead each take an attribute or a slot of the same "
                    "name; the attribute wins if both are passed, and markup in the "
                    "attribute prints as source. Page controls go in actions, and "
                    "anything beside the title in trailing, which sits outside the "
                    "<h1> so it is not read as part of the page name. mark follows "
                    "the title inside the heading and is read as part of it, so put "
                    "nothing meaningful there. breadcrumb_actions must stand no "
                    "taller than a line of trail text, or it pushes the heading "
                    "down."
                ),
            ),
            Component(
                slug="sortable-table",
                tag="c-n26.sortable-table",
                template="n26/sortable_table.html",
                react_adapters=("SortableTable",),
                summary="A table with clickable sort headers, group controls and distinct group headings.",
                parts=(
                    Part(
                        "c-n26.sortable-table.group",
                        "n26/sortable_table/group.html",
                        "The shaded group heading shared by Cotton and React tables.",
                    ),
                ),
                notes=(
                    "The React SortableTable adapter in n26/frontend/ui owns the controls, headers and group headings. "
                    "Callers supply prepared rows, grouping, permitted URLs and a row renderer; campaign gangs and territories share it. "
                    "Use this Cotton wrapper for plain text and numeric cells with local view state. "
                    "Use the controlled React adapter when a page owns URL state, richer cells or server actions."
                ),
            ),
            Component(
                slug="section",
                tag="c-n26.section",
                template="n26/section.html",
                summary="A titled block of a page, with an optional count and controls.",
                notes=(
                    "Use a section for a main part of the page. It has an h2 and "
                    "the section heading style. Nest a :subsection for each group "
                    "inside it, with an h3 and the smaller group style. In React, "
                    "use SectionHeading with level 2, then level 3 and the group "
                    "variant. The count belongs with its title. Give the section "
                    "an id to link to it below the site header. "
                    "Use :boxed to place the same heading and actions in a card. "
                    "Add :flush when a table supplies its own padding. "
                    "Use help_text for extra context and name the help button "
                    "with help_label."
                ),
            ),
            Component(
                slug="about",
                tag="c-n26.about",
                template="n26/about/index.html",
                summary=(
                    "The explanation column for a library entry, built from a Prose "
                    "object."
                ),
                notes=(
                    "It draws the three lists n26.library.prose compiles: "
                    "Referenced by, how anyone comes to have it; Does, what it does "
                    "once they have it, in the order the rules apply it; and "
                    "Assigned to, the player-side tally. It renders nothing when "
                    ":prose is missing or every list is empty, so do not wrap it in "
                    "a layout that assumes an aside. The compiler holds no URLs, so "
                    "views fill the addresses in, and a sentence whose subject has "
                    "no page renders as plain words."
                ),
                parts=(
                    Part(
                        "c-n26.about.sentence",
                        "n26/about/sentence.html",
                        (
                            "A statement about a piece of content, linked where its "
                            "subject has a page, with its hint behind hover or "
                            "focus."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="layout",
                tag="c-n26.layout",
                template="n26/layout.html",
                react_adapters=("Stack", "InlineGroup", "SplitRow"),
                summary="Spacing for vertical stacks and wrapping horizontal groups.",
                notes="Use Form Actions for form submissions and Action Bar for labelled toolbars.",
            ),
            Component(
                slug="typography",
                tag="c-n26.typography",
                template="n26/typography.html",
                react_adapters=(
                    "SectionHeading",
                    "Text",
                    "StatusText",
                    "LiveRegion",
                    "InlineError",
                ),
                summary="Section headings and supporting text.",
                notes="Choose the element for the document outline and the variant for its size and emphasis.",
            ),
            Component(
                slug="prose",
                tag="c-n26.prose",
                template="n26/prose.html",
                summary="A block of authored HTML copy, styled as readable rich text.",
                notes=(
                    "Use it for copy a template writes and c-n26.rich-text for copy "
                    "the database stores; both go through the same .rich-text rules "
                    "in app.css. Put already-safe HTML in the slot, because this "
                    "wrapper does not sanitise. Write plain HTML tags rather than "
                    "components, since the styling reaches them by descendant "
                    "selector. It caps at max-w-prose unless :measure is False, "
                    "which is what to pass where a card, column or dialog already "
                    "constrains the width."
                ),
            ),
            Component(
                slug="flow-layout",
                tag="c-n26.flow-layout",
                template="n26/flow_layout.html",
                summary="Places workflow progress beside the form when space allows.",
                notes=(
                    "Pass Flow Progress in the progress slot. Put the fields and "
                    "footer actions in the default slot. Narrow containers place "
                    "the steps above the form."
                ),
            ),
            Component(
                slug="flow-progress",
                tag="c-n26.flow-progress",
                template="n26/flow_progress.html",
                react_adapters=("FlowProgress",),
                summary="The ordered steps in a workflow.",
                notes=(
                    "Use the sidebar layout inside flow-layout to place steps "
                    "beside the form. At narrow widths it groups steps before "
                    "and after the current step. Supply links for stages that "
                    "the player can revisit."
                ),
            ),
            Component(
                slug="action-facts",
                tag="c-n26.action-facts",
                template="n26/action_facts.html",
                react_adapters=(
                    "ActionFacts",
                    "ActionDetail",
                    "ActionText",
                    "ActionAttempts",
                    "ActionFooterLink",
                ),
                summary="Prepared reviews, stored results and consequences in an action flow.",
                notes=(
                    "Use the same summary for review and completion. The section "
                    "heading and footer show whether the result is proposed or "
                    "applied. Carry a recorded random result through both states "
                    "with Roll result. For undo, show the applied result and use "
                    "a warning alert to explain what undoing will change."
                ),
            ),
            Component(
                slug="payment-figures",
                tag="c-n26.payment-figures",
                template="n26/payment_figures.html",
                react_adapters=("PaymentFigures",),
                summary="Available balance and price for one payment resource.",
            ),
            Component(
                slug="bulk-selection",
                react_only=("BulkSelection",),
                summary="Select or clear a whole list and see how many options are selected.",
                notes=(
                    "Use BulkSelection above one set of checkboxes, as on the campaign "
                    "asset form. Give the group a label such as ‘Select all assets’. "
                    "Use the same list for both counts and the All and None actions. "
                    "A dash in the first checkbox marks a partial selection."
                ),
            ),
            Component(
                slug="counter-adjustment",
                react_only=("CounterAdjustment", "CounterChangeField"),
                summary="Preview a change to a gang or fighter counter before saving.",
                notes=(
                    "Omit page from CounterAdjustment to preview changes without saving. "
                    "Pass the displayed total as value and the stored amount as recorded. "
                    "Contributions stay in the total when the recorded amount reaches "
                    "its minimum. Use CounterChangeField with useCounterChange when "
                    "a dialog also needs the pending change, as in Fighter Edit."
                ),
            ),
            Component(
                slug="filter-form",
                react_only=("FilterForm", "FilterChoice"),
                summary="Apply several filters together and keep the result in the URL.",
                notes=(
                    "Use FilterForm above a list when the player chooses several filters "
                    "before seeing results. Gang History, Campaign Log and Battles use "
                    "this arrangement. For instant results as someone types, use SearchBar. "
                    "Pass the unfiltered URL as action. Restore the submitted values from "
                    "the query and pass clearHref only when a filter or sort is active. "
                    "Use FilterChoice for a select and Field for other controls. "
                    "The examples use FilterPreview to keep results on this page. "
                    "In the app, Django handles the GET request."
                ),
            ),
            Component(
                slug="form-actions",
                tag="c-n26.form-actions",
                template="n26/form_actions.html",
                react_adapters=("FormActions",),
                react_alternatives=("CommandActions",),
                react_note="Use CommandActions for a command workflow that handles save errors and retries.",
                summary="Group Cancel, optional actions and the submit button at the end of a form.",
                notes=(
                    "In React, pass submitLabel and a cancelUrl to FormActions. "
                    "Set pending while the form submits. In Cotton, use "
                    "submit_label and cancel_url. Omit the Cancel link when "
                    "there is no destination to return to. "
                    "For a destructive or multi-action form, supply your own "
                    "controls as children in React. In Cotton, use submit_variant "
                    "or put extra actions in the default slot. "
                    "Give alternative submits a name and value and check which "
                    "action Enter triggers. "
                    "Associate each field with its error and clear the message when "
                    "the field changes. Pass the number of "
                    "remaining errors as issueCount in React or issue_count in Cotton."
                ),
            ),
            Component(
                slug="form-page",
                full_width_preview=True,
                tag="c-n26.form-page",
                template="n26/form_page.html",
                react_adapters=("WorkflowPage", "WorkflowLayout"),
                react_alternatives=("CommandFormPage",),
                react_note="Use CommandFormPage for a save with errors and retry. Use WorkflowPage for a custom footer or WorkflowLayout for a page without a form. Set fullWidth for a wide workspace with profiles or tables alongside progress.",
                summary=(
                    "The wrapper for a form screen: heading, non-field errors, "
                    "fields and footer."
                ),
                notes=(
                    "It draws the <form> tag itself, so put the CSRF token in the "
                    "default slot and pass the fields. header_actions is the "
                    "heading's controls; actions is extra footer controls beside "
                    "the submit. The footer draws only when actions, submit_label "
                    "or cancel_url is set. Declare every slot you intend to fill: a "
                    "slot this wrapper does not declare is not empty when nobody "
                    "fills it; it holds whatever the page has under that name. "
                    "max-w-3xl is a cap, so nothing inside may set a measure of its "
                    "own."
                ),
            ),
            Component(
                slug="form-section",
                tag="c-n26.form-section",
                template="n26/form_section.html",
                react_adapters=("FormSection",),
                summary="A form section with an optional heading and introduction.",
                notes=(
                    "Use a section for each major topic on the page. Its title "
                    "renders as an h2. Within a section, use c-n26.form-fieldset "
                    "to give controls that share a purpose a common legend."
                ),
            ),
            Component(
                slug="form-fieldset",
                tag="c-n26.form-fieldset",
                template="n26/form_fieldset.html",
                summary="A native fieldset with a legend and optional group instructions.",
                notes=(
                    "Use it for controls users need to understand together, such as "
                    "start and end dates. Give each control a label. Pass a unique "
                    "id with description to associate the instructions with the set."
                ),
            ),
            Component(
                slug="divided-list",
                react_only=("DividedList", "DividedListItem"),
                summary="A stacked list whose rows share one horizontal rule.",
                notes=(
                    "Use DividedList inside a boxed FormSection or card when "
                    "each row is a name with an optional action. Put every row "
                    "in a DividedListItem so the first and last padding stay "
                    "with the surrounding section. Keep the row content in the "
                    "item. Campaign settings, campaign asset types and "
                    "Dismissed choices already use this arrangement."
                ),
            ),
            Component(
                slug="colour-picker",
                tag="c-n26.colour-picker",
                template="n26/colour_picker.html",
                react_adapters=("ColourPicker",),
                summary=(
                    "A grid of colour swatches to pick one from, plus a none choice."
                ),
                notes=(
                    "Each radio is visually hidden with its swatch styled "
                    "through peer-checked, so it stays a real input in a real "
                    "label: keyboard-reachable, submitting with no JavaScript, "
                    "and announcing its colour's name. None is a real radio "
                    "with an empty value, which is how a picker can be returned "
                    "to no colour and how a redrawn form distinguishes 'no "
                    "colour' from 'not chosen yet'. Every entry in :colours "
                    "needs a key in :swatches, written as literal class names, "
                    "because Tailwind never emits a class built from a "
                    "variable."
                ),
            ),
            Component(
                slug="filter-select",
                tag="c-n26.filter-select",
                template="n26/filter_select.html",
                summary=(
                    "A native select upgraded to a searchable list once it has "
                    "enough options."
                ),
                notes=(
                    "Put a real <select> in the default slot: that select is what "
                    "posts, so with scripting off the plain select still works. "
                    "React replaces it only once it counts min_options or more, "
                    "so short lists are left alone. The slot must hold a select; "
                    "anything else and this does nothing, with no error. "
                    "c-ui.combobox cannot serve here, because its name is an Alpine "
                    "binding and its options are a <template>, so unscripted it "
                    "posts nothing."
                ),
            ),
            Component(
                slug="radio-option",
                tag="c-n26.radio-option",
                template="n26/radio_option.html",
                react_adapters=("RadioOption",),
                summary="A native radio option with a label and optional description.",
                notes=(
                    "Options in one choice share a name. Use RadioOption inside "
                    "a React form."
                ),
            ),
            Component(
                slug="radio-cards",
                tag="c-n26.radio-cards",
                template="n26/radio_cards/index.html",
                react_adapters=("RadioCards", "RadioCard"),
                summary=(
                    "A fieldset of radio options, laid out as a wrapping grid of cards."
                ),
                parts=(
                    Part(
                        "c-n26.radio-cards.card",
                        "n26/radio_cards/card.html",
                        "An option card: a radio, a name, a badge and a line of detail.",
                        required=True,
                    ),
                ),
                notes=(
                    "Use cards when players need to compare details before choosing "
                    "one option. Give all the options the same name. Cards share "
                    "the row equally. Set min to the preferred minimum width. In "
                    "narrower spaces, cards stack and stay inside the group. "
                    "React RadioCard wraps text by default. Set wrap on "
                    "c-n26.radio-cards.card in Cotton for the same behaviour. "
                    "Pass form and name together in Cotton to show field errors."
                ),
            ),
            Component(
                slug="choice-offer",
                tag="c-n26.choice-offer",
                template="n26/choice_offer.html",
                summary="Radio cards for a ChoiceOffer that is settled in one submit.",
                parts=(
                    Part(
                        "c-n26.radio-cards",
                        "n26/radio_cards/index.html",
                        "A group heading and the option cards under it.",
                        required=True,
                    ),
                ),
                notes=(
                    "Pass a ChoiceOffer as :offer, and use c-n26.choice-picks "
                    "instead where the offer has takes_several. Every group shares "
                    "one input name, which keeps a single selection across the "
                    "whole list; the headings only group the options. "
                    "labelled_by prefixes each group's id so an external "
                    "heading can name the list. Nothing here is specific to what is "
                    "being picked, so a skill, a pick and an affiliation can share "
                    "a screen. The caller supplies the empty state."
                ),
            ),
            Component(
                slug="choice-picks",
                tag="c-n26.choice-picks",
                template="n26/choice_picks.html",
                summary=(
                    "Add and remove controls for a ChoiceOffer settled one pick at "
                    "a time."
                ),
                notes=(
                    "Pass a ChoiceOffer with takes_several as :offer, and use "
                    "c-n26.choice-offer where the whole list is settled in one "
                    "submit. Each option draws Add, Remove or both, as plain "
                    "submits drawn like links, so sit it inside the page's form: "
                    "Add submits name, Remove submits remove_name, and only the "
                    "clicked button is sent. When the choice is full, only what it "
                    "already holds is listed."
                ),
            ),
            Component(
                slug="arrival-block",
                tag="c-n26.arrival-block",
                template="n26/arrival_block.html",
                summary=(
                    "A headed block of the questions an author attached to a newly "
                    "arrived slot."
                ),
                parts=(
                    Part(
                        "c-n26.arrival-question",
                        "n26/arrival_question.html",
                        (
                            "An arriving choice: the same picker the pick screen "
                            "draws, with a line naming what is chosen."
                        ),
                        required=True,
                    ),
                ),
                notes=(
                    "Put the questions in the default slot. This draws no form and "
                    "no control of its own: the page's form wraps every block so "
                    "Continue submits them together, and Continue and Skip sit once "
                    "at the foot of the screen. The heading and words are the "
                    "author's."
                ),
            ),
            Component(
                slug="roll-table",
                tag="c-n26.roll-table",
                template="n26/roll_table.html",
                summary=(
                    "The controls that roll on a choice's table, or record a roll "
                    "made at the table."
                ),
                notes=(
                    "It must sit inside the pick form and draws plain submits with "
                    "no form of its own. The visually hidden Enter submit comes "
                    "first, because HTML's default submit is the first in the form "
                    "and Enter in the number field must post enter, not roll. That "
                    "field carries no min or max: HTML validation on one field "
                    "would block every other button on the page's form, and the "
                    "server does not accept a number the die cannot produce."
                ),
            ),
            Component(
                slug="roll-result",
                tag="c-n26.roll-result",
                template="n26/roll_result.html",
                react_adapters=("RollResult", "Die"),
                react_note="Pass a number to Die in React and a string to c-n26.die in Cotton.",
                summary=(
                    "The outcome of a recorded roll, above the table it was rolled on."
                ),
                parts=(
                    Part(
                        "c-n26.die",
                        "n26/die.html",
                        (
                            "A six-sided die face drawn as pips, with its number "
                            "announced in words."
                        ),
                    ),
                ),
                notes=(
                    "It is built from the ledger event that recorded the roll, so a "
                    "reload draws the same result and nothing is rolled by drawing. "
                    "It shows the dice faces when the total identifies them, and "
                    "the figure alone otherwise. It then states where the roll "
                    "landed on the table, that the table has no result for that "
                    "number, or that the result has already been applied. It must "
                    "sit inside the pick form, which has to carry the roll key in a "
                    "hidden field; a spent roll draws no buttons."
                ),
            ),
            Component(
                slug="pick-list",
                tag="c-n26.pick-list",
                template="n26/pick_list/index.html",
                react_adapters=("PickList", "PickBox", "PickLegend"),
                summary="Keep selected skills in view while searching for more.",
                react_note=(
                    "Pass choices as PickListProps. Cotton uses pick_list_props to mount the same React control. "
                    "The React examples use skill and useSkillPreview from pick-list/skills.ts "
                    "to supply sample data and save locally."
                ),
                notes=(
                    "Use it for a library too long to scan, such as every subtype "
                    "or every special rule. What is held is ticked boxes, and "
                    "add_label opens the rest as a quick-switcher panel. Drawn as "
                    "the pick-list React island. The panel only ticks boxes and adds "
                    "no input of its own, so every submitted value is a ticked box. "
                    "save names the submit button, disabled until a box changes; "
                    "reset_form names the form a Reset button submits. A disabled "
                    "box submits nothing, so the view applying the changes must "
                    "not treat its absence as unticked. :grouped draws each group "
                    "under its own name."
                ),
                parts=(
                    Part(
                        "c-n26.pick-list.box",
                        "n26/pick_list/box.html",
                        (
                            "A tickable option, the same line whether held or "
                            "offered. The page draws it until the island mounts."
                        ),
                    ),
                ),
            ),
            Component(
                slug="tick-list",
                tag="c-n26.tick-list",
                template="n26/tick_list.html",
                react_adapters=("TickList", "TickListGroup", "TickListOption"),
                react_alternatives=("PickList",),
                react_note="TickList shows all the choices. PickList adds a searchable panel.",
                summary="A grouped list of options to tick, as native checkboxes.",
                notes=(
                    "It must sit inside a form and runs no script, so what arrives "
                    "ticked is what the server rendered. Every box submits under "
                    "one name across every group; the headings only group the "
                    "options. An option a rule grants is ticked and disabled, "
                    "naming what grants it. A disabled box posts nothing, so the "
                    "view applying the changes must skip granted options rather "
                    "than treat their absence as unticked. An empty offer draws "
                    "nothing, so the page has to explain why it is empty."
                ),
            ),
            Component(
                slug="checkbox-card",
                tag="c-n26.checkbox-card",
                template="n26/checkbox_card.html",
                react_adapters=("CheckboxCard", "CheckboxCardItem", "CheckboxCardMeta"),
                summary="A checkbox drawn as a card whose body stays interactive.",
                notes=(
                    "Use it where the card holds ticks of its own: the kit's "
                    "checkbox cards make the whole surface the toggle, so a click "
                    "on an inner control would toggle the card. A React island "
                    "draws it from data: pass the nested ticks as :items "
                    "(CheckboxCardItem rows built in Python) and meta as text. "
                    "While the box is clear the ticks are dimmed and inert, which "
                    "blocks interaction and focus but not submission. static draws "
                    "the card from its slots with no island, for a fallback inside "
                    "another React region."
                ),
            ),
            Component(
                slug="divider",
                tag="c-n26.divider",
                template="n26/divider.html",
                react_adapters=("Divider",),
                summary=(
                    "A horizontal rule that can carry a label or icons in the middle."
                ),
                notes=(
                    "Use the label to state the relationship the rule marks, such "
                    'as "or" to make the block below an alternative to the one '
                    "above. The label needs no background, so it works over any "
                    "page colour. With nothing in the middle it draws a plain rule "
                    "and adds no gap."
                ),
            ),
            Component(
                slug="coming-soon",
                tag="c-n26.coming-soon",
                template="n26/coming_soon.html",
                summary=(
                    "A centred placeholder for a section that exists but is not "
                    "built yet."
                ),
                notes=(
                    "Do not use it for an empty list: a list's own empty slot "
                    "suggests a different search, while this says the section is "
                    "not built yet. It draws no illustration "
                    "and nothing to click. Whitespace-only slot content counts as "
                    "empty, so the subtitle line is dropped."
                ),
            ),
            Component(
                slug="count-badge",
                tag="c-n26.count-badge",
                template="n26/count_badge.html",
                react_adapters=("CountBadge",),
                summary="A small filled pill saying how many are waiting.",
                notes=(
                    'Pass the count as :count. Written count="{{ n }}" it arrives '
                    'as the string "0", which is truthy, so a control with nothing '
                    "waiting still gets a badge. The visible number caps at max, "
                    "since three digits would widen the pill past the control it "
                    "sits on. The number is hidden from assistive tech and label is "
                    "what makes it announced, so do not pass one inside a control "
                    "whose own aria-label already carries the count. The caller "
                    "positions it: the same pill can sit on a button's corner or "
                    "in a line of text."
                ),
            ),
            Component(
                slug="name-list",
                tag="c-n26.name-list",
                template="n26/name_list.html",
                react_adapters=("NameList",),
                summary="A compact list of names that wrap independently.",
                notes="Pass counted names and an accessible label. Punctuation stays inside each item; an optional href links each name to the same page.",
            ),
            Component(
                slug="statline",
                tag="c-n26.statline",
                template="n26/statline/index.html",
                summary=(
                    "A profile's characteristics as a compact strip, or as the "
                    "book's stacked groups."
                ),
                notes=(
                    "build_statline() in n26/core/render.py serves a model profile "
                    "and a weapon profile alike, and the divider and the tint come "
                    "from is_first_of_group and is_highlighted on StatlineTypeStat. "
                    "The arith tag library is required: sub and at_least are not "
                    "Django built-ins, and a missing load raises "
                    'TemplateSyntaxError. layout="book" pads Type and XP onto the '
                    "last group, with type_line as the switch; xp without it is "
                    "dropped. It is not built on c-ui.table, so a class on a cell "
                    "still applies."
                ),
                needs=(ALPINE, KIT_JS),
                parts=(
                    Part(
                        "c-n26.statline.header",
                        "n26/statline/header.html",
                        (
                            "The <th> cells for one group, with optional leading "
                            "and trailing cells."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-n26.statline.cells",
                        "n26/statline/cells.html",
                        (
                            "The <td> cells for one group, marking a modified value "
                            "and naming what changed it."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-n26.statline.edit",
                        "n26/statline/edit.html",
                        (
                            "The same characteristics as boxes to type in, for the "
                            "authoring pages."
                        ),
                    ),
                ),
            ),
            Component(
                slug="record-table",
                tag="c-n26.record-table",
                template="n26/record_table/index.html",
                react_adapters=(
                    "RecordTableControls",
                    "CampaignListRow",
                    "GangListRow",
                ),
                react_alternatives=("RecordIndex",),
                react_note=(
                    "Use RecordIndex with CampaignListRow or GangListRow for a React list. "
                    "RecordTableControls adds search and filters to a Cotton list."
                ),
                summary="Search a list of gangs or campaigns and open a record.",
                parts=(
                    Part(
                        "c-n26.record-table.gang-row",
                        "n26/record_table/gang_row.html",
                        "A gang listing: its name, type, wealth and controls.",
                    ),
                    Part(
                        "c-n26.record-table.campaign-row",
                        "n26/record_table/campaign_row.html",
                        (
                            "A campaign listing: its name, type, arbitrator, status "
                            "and participation counts."
                        ),
                    ),
                ),
                notes=(
                    "Typing a name or choosing a type filters the records already on "
                    "the page. Set action to search the full list on the server when "
                    "the player submits Search. Leave it empty for local filtering. "
                    "Use the menu layout for a gang the player can manage and view "
                    "for a directory entry. In Cotton, put the rows in the default "
                    "slot and set mine_only to offer the ownership switch. Turning "
                    "it off keeps the search and adds everyone=1."
                ),
            ),
            Component(
                slug="changelog",
                tag="c-n26.changelog",
                template="n26/changelog/index.html",
                summary="A headed list of changelog entries, newest first.",
                parts=(
                    Part(
                        "c-n26.changelog.entry",
                        "n26/changelog/entry.html",
                        "An entry: a title, a two-line body preview, a date, and optional tags.",
                    ),
                ),
                notes=(
                    "Slot the entries; whitespace-only content counts as empty "
                    "and draws the empty message instead. The header renders "
                    "when heading or href is set, and the view-all link sits in "
                    "the heading rather than as a last line, so every line in "
                    "the list opens an entry. Nothing loads more entries, so "
                    "slot everything that should show. Set align_rule on Home, "
                    "where the heading sits beside the Gangs tabs."
                ),
            ),
            Component(
                slug="tally",
                tag="c-n26.tally",
                template="n26/tally.html",
                react_adapters=("Tally",),
                summary=(
                    "A stack of labelled figures that add up, label left and value "
                    "right."
                ),
                notes=(
                    "Each fact carries its own ruled and strong flags. Read them "
                    "off the fact and never off its position, because a tally may "
                    "hold more than one total. A rule above a fact is how a total "
                    "is marked off, and the two flags usually travel together."
                ),
            ),
            Component(
                slug="activity-card",
                tag="c-n26.activity-card",
                template="n26/activity_card/index.html",
                summary="An open action, its figures, and the button that completes it.",
                parts=(
                    Part(
                        "c-n26.activity-card.body",
                        "n26/activity_card/body.html",
                        (
                            "The tally, any extra body content, and the form that "
                            "completes the action, drawn the same boxed or not."
                        ),
                    ),
                ),
                notes=(
                    "Pass only an open action. Starting one is the job of the "
                    "card's container, which on the gang sheet is "
                    "c-n26.activities-square. The title, mark, help and tally all "
                    "come from :card. Extra markup goes in the named body slot and "
                    "sits above the complete form, so fields there do not submit. "
                    "Pass :boxed as a boolean, not the string False; boxed=False "
                    "drops the card and the eyebrow for a caller that has drawn its "
                    "own box. The complete button posts and is never a link, "
                    "because following a link must not end an action."
                ),
            ),
            Component(
                slug="activities-square",
                tag="c-n26.activities-square",
                template="n26/activities_square/index.html",
                summary=(
                    "A gang's open actions, its waiting steps, and the control that "
                    "starts a new one."
                ),
                notes=(
                    "Use it in the Actions tab or the management column. Pass one "
                    "square with only the controls the owner may use. Post-battle "
                    "uses the same next-step layout as ransom and Clean House. "
                    "History is a link in the header; the square does not list "
                    "past events. "
                    "The nothing-open message shows only when nothing is running and "
                    "nothing is waiting. The start control is a form, as is any "
                    "waiting step that acts on the click, because following a link "
                    "must not change the roster."
                ),
            ),
            Component(
                slug="founding-mark",
                tag="c-n26.founding-mark",
                template="n26/founding_mark.html",
                react_adapters=("FoundingMark",),
                summary="The violet flag that marks a founding action or allowance.",
                notes=(
                    "Use the same mark wherever founding Trade Points appear, so "
                    "those places read as one feature. The colour lives on the "
                    "wrapper, so every call site draws the same violet; class is "
                    "forwarded to the inner icon, and a colour utility there "
                    "overrides the mark. Do not draw it in the accent colour or the "
                    "green of a completing button, or it looks like a control. "
                    "Pass label where the flag is the only marker of founding."
                ),
            ),
            Component(
                slug="wealth",
                tag="c-n26.wealth",
                template="n26/wealth/index.html",
                react_adapters=("GangListFigures",),
                react_note='Use GangListFigures for the model count and balances in a list. It matches lead="models" in Cotton. Use GangFigures on a gang sheet for roster details and linked values.',
                summary=(
                    "A gang's Trade Points or model count, then rating, credits, "
                    "stashed equipment value and wealth, as a figure strip."
                ),
                needs=(ALPINE, KIT_JS),
                parts=(
                    Part(
                        "c-n26.wealth.figure",
                        "n26/wealth/figure.html",
                        (
                            "A labelled figure in the strip: the short name or an "
                            "icon over its value, or a dash when unset."
                        ),
                    ),
                ),
                notes=(
                    "Pass the whole GangSheet as :sheet rather than loose integers, "
                    "which in the same units are easy to swap and hard to notice. "
                    "Rating, credits, stashed equipment value and wealth read left to right as the "
                    "sum they make. Trade Points lead, behind a rule, because they "
                    "are not money and not part of that sum. A zero is a real "
                    "figure and only an unset value draws a dash, which is how a "
                    "shut trading post and unlimited credits are shown. It is a "
                    "definition list, and its short names carry real tooltips. "
                    'Pass lead="models" to put the number of living models first '
                    "instead of Trade Points, as the gang lists do. The sheet must "
                    "then carry model_count."
                ),
            ),
            Component(
                slug="gang-figures",
                tag="c-n26.gang-figures",
                template="n26/gang_figures/index.html",
                react_adapters=("GangFigures",),
                summary="Open the roster breakdown and check a gang’s balances.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    "Use GangFigures on the gang sheet and wherever a player may "
                    "spend credits, including Hire and Equip. The roster button "
                    "takes its count from the breakdown it opens. When space is "
                    "tight the five figures move together below the button. "
                    "Keep the button outside the wealth section so a purchase "
                    "can replace the balances without closing the breakdown."
                ),
            ),
            Component(
                slug="roster-summary",
                tag="c-n26.roster-summary",
                template="n26/roster_summary.html",
                react_adapters=("RosterBreakdown",),
                summary=(
                    "A gang's model count, which opens a breakdown of the roster."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "The count is the trigger: it opens two views of the roster "
                    "in two tabs, one by profile and rank and one of every model "
                    "with its pinned rating, both in the roster's own order, pets "
                    "after their keepers. The ratings total is the sum of the "
                    "models listed, which the gang's own rating figure need not "
                    "equal, since a gang's worth can include stashed gear no model "
                    "holds. The number carries no unit: it counts models, not "
                    "credits. It is usually drawn through c-n26.gang-figures rather "
                    "than on its own."
                ),
            ),
            Component(
                slug="detail-list",
                tag="c-n26.detail-list",
                template="n26/detail_list/index.html",
                summary=(
                    "A wrapping strip of labelled facts, each value also the "
                    "control that edits it."
                ),
                needs=(ALPINE, KIT_JS, FOCUS),
                parts=(
                    Part(
                        "c-n26.detail-list.row",
                        "n26/detail_list/row.html",
                        (
                            "A labelled fact, as text or as a button that opens "
                            "what edits it."
                        ),
                    ),
                    Part(
                        "c-n26.detail-list.heading",
                        "n26/detail_list/heading.html",
                        "A group title marking where the next run of facts starts.",
                    ),
                ),
                notes=(
                    "Put c-n26.detail-list.row and .heading children inside; "
                    "other markup breaks the dt and dd pairing. Give each fact "
                    "one control however many values it holds: three skill sets "
                    "get one button, not three. Spacing lives on the list, so a "
                    "fact hidden by a permission check cannot leave a gap."
                ),
            ),
            Component(
                slug="card-choice",
                tag="c-n26.card-choice",
                template="n26/card_choice.html",
                react_adapters=("CardChoice", "ChoiceVisibilityButton"),
                summary="A card value or prompt that opens its choice picker.",
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "Use this for choices on gang, fighter and campaign cards. "
                    "A picker URL makes the value a subtle button. Without a URL "
                    "the value stays text. Supply a specific prompt for actions "
                    "such as Add or Choose tier."
                ),
                react_note=(
                    "Pass the control and value separately. CardControlsContext "
                    "supplies the handler for dismissing or restoring choices."
                ),
                parts=(
                    Part(
                        "c-n26.choice-dismiss",
                        "n26/choice_dismiss.html",
                        "Dismisses an open choice or restores a dismissed one.",
                    ),
                ),
            ),
            Component(
                slug="choice-slots",
                tag="c-n26.choice-slots",
                template="n26/choice_slots.html",
                summary=(
                    "Detail-list lines for a model's choice slots, settled or still "
                    "open."
                ),
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "Place these rows in a c-n26.detail-list. Each choice uses "
                    "c-n26.card-choice so repeated labels share a row and each "
                    "value keeps its own picker and dismissal controls."
                ),
            ),
            Component(
                slug="campaign-block",
                tag="c-n26.campaign-block",
                template="n26/campaign_block.html",
                summary=(
                    "A gang's campaign choices, assets and counters under its campaign name."
                ),
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "Show this card in the Campaign tab or the management column. "
                    "Each counter and label occupies a separate row. "
                    "An asset's line is labelled with the "
                    "campaign type's word for its asset type. A holding links to "
                    "the campaign's assets, because another gang may hold it next, "
                    "and adds nothing to the gang's rating. Counter controls draw "
                    "only where the line carries an address, which "
                    "n26.core.views.owned.link_counters fills for the gang's owner "
                    "alone. Do not build campaign links from a URL name here. "
                    "The post_cycle prop adds the gang's latest sequence below its campaign details."
                ),
            ),
            Component(
                slug="campaign-figures",
                tag="c-n26.campaign-figures",
                template="n26/campaign_figures.html",
                summary="A campaign's headline counts as a figure strip.",
                needs=(ALPINE, KIT_JS),
                notes=(
                    "It is built from c-n26.wealth.figure, so the campaign page and "
                    "the gang sheet draw one strip from one place. Every figure "
                    "passes an empty unit, because none of these counts is money "
                    "and the figure otherwise defaults to a credits sign. It takes "
                    "the whole sheet and reads the gang count off its own property, "
                    "since a :value attribute takes a variable and never a filter. "
                    "The strip does not wrap: overflow scrolls sideways instead."
                ),
            ),
            Component(
                slug="post-cycle-summary",
                tag="c-n26.post-cycle-summary",
                template="n26/post_cycle_summary.html",
                summary="Shows each gang’s cycle income, fighter actions and phase entry credits.",
                notes="Use one table per ended cycle. Set subsection when placing it inside Campaign progress. Paid phase credits open a receipt popover.",
            ),
            Component(
                slug="campaign-gangs",
                tag="c-n26.campaign-gangs",
                template="n26/campaign_gangs.html",
                summary=(
                    "Every gang in the campaign, with its counters, labels and "
                    "assets, as one table."
                ),
                notes=(
                    "React renders the compact table and updates sorting and label grouping in place. "
                    "Viewing preferences use stable column identifiers in the URL and support Back/Forward. "
                    "Numeric counters stay in columns; over-budget status, labels, assets and actions "
                    "share one wrapping detail line. On phones the figures form a grid. "
                    "The prepared sheet supplies permitted links and preloaded owner badges. "
                    "Counter and starting-roll dialogs belong in separate page hosts; their updates "
                    "replace the Django wrapper around the island."
                ),
            ),
            Component(
                slug="campaign-assets",
                tag="c-n26.campaign-assets",
                template="n26/campaign_assets.html",
                summary=(
                    "Every asset of one asset type, showing who holds each and its "
                    "available actions."
                ),
                needs=(KIT_JS,),
                notes=(
                    "Call it once per transferable asset type. The shared SortableTable React adapter draws the "
                    "clickable column headers, view controls and group headings used by the campaign gangs table. "
                    "Income, boon text and permitted action links remain attached to each separate holding. "
                    "Inventory preferences use asset_sort and asset_group in the URL and support Back/Forward. "
                    "React owns the table and its action menus; existing Django dialogs stay outside it. "
                    "The setup summary sits below the title in the section header."
                ),
            ),
            Component(
                slug="stash",
                tag="c-n26.stash",
                template="n26/stash/index.html",
                summary="A gang's stored gear, as a card in the roster's grid.",
                parts=(
                    Part(
                        "c-n26.stash.group",
                        "n26/stash/group.html",
                        "A labelled list of one kind of stored gear.",
                    ),
                ),
                notes=(
                    "It takes a slot among the model cards, so moving equipment "
                    "between a card and the stash happens on one screen. An empty "
                    "stash still draws the card, because a slot that came and went "
                    "with the contents would move every model after it around the "
                    "grid. :total is the stash rating and has to be passed, since a "
                    "stacked line shows the rating for one copy. Stashed gear "
                    "counts in the gang's wealth, not in the models' rating. "
                    "Credits and equipment value have separate labelled lines; "
                    "the controls slot sits beside the credits balance. The "
                    "gear list scrolls after a maximum height. Each line's menu is "
                    "a c-n26.action-menu, whose panel is fixed, so that box does "
                    "not clip it."
                ),
            ),
            Component(
                slug="model-header",
                tag="c-n26.model-header",
                template="n26/model_header.html",
                react_adapters=("ModelHeader", "ModelScreenTabs"),
                summary="The fighter’s name and rank with links to Edit, Equip and Options.",
                needs=(ALPINE, FOCUS),
                notes=(
                    "Keep the links directly below the name and gang totals. A long "
                    "equipment list should never move them. In React, pass the tabs "
                    "from model_screen_tabs to ModelHeader and put the card in its "
                    "children. Use tabActions for a menu beside the links. In Cotton, "
                    "set active to edit, equip or options. Equip stays current when "
                    "the equipment list changes. Options stays current after switching "
                    "to a fighter without choices."
                ),
            ),
            Component(
                slug="rating-baseline",
                tag="c-n26.rating-baseline",
                template="n26/rating_baseline.html",
                react_adapters=("RatingBaseline",),
                summary="The base rating without a manual override, beside its label.",
            ),
            Component(
                slug="rating-receipt",
                tag="c-n26.rating-receipt",
                template="n26/rating_receipt.html",
                react_adapters=("RatingReceipt",),
                summary="A model's default rating, override and grouped additions.",
            ),
            Component(
                slug="model-card",
                tag="c-n26.model-card",
                template="n26/model_card/index.html",
                react_adapters=(
                    "ModelCard",
                    "ModelCardBody",
                    "ModelPreview",
                    "ModelPicture",
                    "ModelCardTools",
                    "SheetMember",
                    "ModelCardTabs",
                    "ModelStatusLink",
                ),
                react_note="ModelPreview renders a preview inside React. The Cotton card mounts its own controls and tabs.",
                summary="A model's card: characteristics, weapons, skills, gear and XP.",
                notes=(
                    "It renders an n26.render.ModelCard the backend assembles in "
                    "one query, so the template computes nothing and nothing here "
                    "changes a statline or a weapon. Every control is drawn from an "
                    "href on the structure, so a print sheet or a hire preview that "
                    "passes none draws none. mode is gang for an owner's roster, "
                    "view for a read-only roster, and edit for the model's own page. "
                    "Wrap a region only one mode draws in "
                    "c-n26.model-card.mode. Only a stored model has an id, so a "
                    'preview must not render an empty anchor, and :tabs="False" '
                    "draws the body without the Card, Lore and Notes strip."
                ),
                needs=(ALPINE, KIT_JS),
                parts=(
                    Part(
                        "c-n26.assignable-lines",
                        "n26/assignable_lines.html",
                        (
                            "A run of assignables, marking the ones that were "
                            "granted rather than bought and writing repeats of one "
                            "as Name (x2)."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-n26.model-card.mode",
                        "n26/model_card/mode.html",
                        (
                            "A region of the card drawn only when the enclosing "
                            "card's mode matches."
                        ),
                    ),
                    Part(
                        "c-n26.model-card.body",
                        "n26/model_card/body.html",
                        (
                            "The rules half of the card, statline, lines and weapon "
                            "table, shared by the tabbed card and the tabless "
                            "preview."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-n26.model-card.prose",
                        "n26/model_card/prose.html",
                        (
                            "A written section of the card, used for the Lore and "
                            "Notes panels."
                        ),
                    ),
                    Part(
                        "c-n26.counter-controls",
                        "n26/counter_controls.html",
                        (
                            "The plus and minus that post a change of one on a "
                            "counter line, drawn only where that line carries an "
                            "address. An optional Adjust link opens amount entry."
                        ),
                    ),
                ),
            ),
            Component(
                slug="picture-box",
                tag="c-n26.picture-box",
                template="n26/picture_box.html",
                summary=(
                    "An edit page's picture section: the picture, its removal and "
                    "its upload."
                ),
                needs=("n26/imagecrop.js", "Cropper.js"),
                notes=(
                    "It draws its own forms, both posting act=picture to action, so "
                    "do not nest it inside another form. crop and max are str() of "
                    "the server's own constants in n26/core/images.py, and a call "
                    "site hands them through from its view rather than spelling the "
                    "shape itself. n26/imagecrop.js redraws this wrapper in place "
                    "after a background save, so the page that action renders must "
                    "carry the same box."
                ),
            ),
            Component(
                slug="picture-input",
                tag="c-n26.picture-input",
                template="n26/picture_input.html",
                react_alternatives=("PictureEditor",),
                react_note="PictureEditor includes a preview and controls for changing the image.",
                summary="A picture upload whose crop is chosen in a dialog.",
                needs=("n26/imagecrop.js", "Cropper.js"),
                notes=(
                    "Picking a file opens a dialog holding a rectangle of the "
                    "declared crop over the picture, dragged and resized with "
                    "Cropper.js. Confirming stages that window on the input so the "
                    "form's own save sends what the dialog showed, and leaving any "
                    "other way clears the pick. Without Cropper.js and "
                    "n26/imagecrop.js it is an ordinary file input, and either way "
                    "the server centre-crops every upload to the same ratio. "
                    ":submit_on_crop saves from the open dialog, so set it only on "
                    "a form that is the picture's own, paired with "
                    "data-crop-fallback."
                ),
            ),
            Component(
                slug="rich-text",
                tag="c-n26.rich-text",
                template="n26/rich_text.html",
                react_alternatives=("RichText", "RichTextField"),
                summary=(
                    "A TinyMCE editor field, and the safe renderer for what it "
                    "produces."
                ),
                needs=(ALPINE, "TinyMCE", "form.media"),
                notes=(
                    "Pass a bound field to render the editor with its Edit and "
                    "Preview switch. Pass only value to render the saved article, "
                    "which runs through safe_rich_text; do not add a safe filter on "
                    "that path. "
                    "It is wrapped in c-ui.field, so label, description and errors "
                    "work as they do on c-ui.input. The page must render {{ "
                    "form.media }} once, and load n26/richtext.js before it, or the "
                    "widget stays a plain textarea."
                ),
            ),
            Component(
                slug="action-bar",
                tag="c-n26.action-bar",
                template="n26/action_bar.html",
                react_adapters=("ActionBar",),
                summary=(
                    "A wrapping line of controls, with a trailing group pushed to "
                    "the far end."
                ),
                notes=(
                    "Lead with the main action if there is one. Keep short "
                    "secondary actions together in a ButtonGroup with More actions "
                    "last. Set surface and spaced to false for a plain React row "
                    "inside a layout that provides its own spacing. Use trailing "
                    "to push a separate control to the far edge."
                ),
            ),
            Component(
                slug="button-group",
                tag="c-n26.button-group",
                template="n26/button_group.html",
                react_adapters=("ButtonGroup",),
                summary="Buttons and links joined into one segmented control.",
                notes=(
                    "Join related actions of the same size. Keep the primary "
                    "action separate so the group can wrap together. A dropdown "
                    "trigger or its wrapper must be a direct child of the group. "
                    "Wrap a lone icon in a span with n26-icon-only to match the "
                    "height of a button with a label."
                ),
            ),
            Component(
                slug="quick-switcher",
                tag="c-n26.quick-switcher",
                template="n26/quick_switcher/index.html",
                react_adapters=("QuickSwitcher",),
                summary=(
                    "A filtered menu of places to go or states to switch to, beside "
                    "the current one."
                ),
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "Fill the default slot with item or choice children, which "
                    "register on this scope. That slot is drawn twice: the panel is "
                    "built from a <template> and does not exist without script, so "
                    "a <noscript> strip repeats the same destinations flat. "
                    "Filtering narrows the items already on the page and makes no "
                    "request. Focus lands in the filter box and stays there, with "
                    "Down and Up moving a highlight through aria-activedescendant, "
                    "Enter following it, and Escape clearing a filter before a "
                    "second Escape closes the panel. hotkey is one letter, bound "
                    "page-wide as Alt+Shift+that letter."
                ),
                parts=(
                    Part(
                        "c-n26.quick-switcher.item",
                        "n26/quick_switcher/item.html",
                        (
                            "A destination: an icon, a label, and a tick when it is "
                            "the current page."
                        ),
                        required=True,
                    ),
                    Part(
                        "c-n26.quick-switcher.choice",
                        "n26/quick_switcher/choice.html",
                        (
                            "An in-page option rather than a destination: a button "
                            "that reports its value and closes the panel."
                        ),
                    ),
                    Part(
                        "c-n26.quick-switcher.of",
                        "n26/quick_switcher/of.html",
                        (
                            "The whole control built from one Switcher structure, "
                            "which is how the application draws every one of them. "
                            "Drawn as the quick-switcher React island: a Switcher "
                            "with a source reads further pages as the list scrolls "
                            "and searches on the server."
                        ),
                    ),
                ),
            ),
            Component(
                slug="action-links",
                tag="c-n26.action-links",
                template="n26/action_links.html",
                react_adapters=("ActionLinks",),
                summary="A wrapping run of text links separated by middle dots.",
                notes=(
                    "Omit unavailable links from the group. The group draws "
                    "a dot between adjacent children. React accepts Link "
                    "children. Cotton also provides an icon slot for a single "
                    "icon before the whole group."
                ),
                parts=(
                    Part(
                        "c-n26.action-link",
                        "n26/action_link.html",
                        (
                            "A text link in the run, with an optional leading icon "
                            "and a danger tone."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="print-sheet",
                tag="c-n26.print.sheet",
                template="n26/print/sheet.html",
                summary=(
                    "The paper: page size, margins, and the geometry everything "
                    "else measures from."
                ),
                notes=(
                    "Exactly one per document. @page is a document-level rule with "
                    "no element to scope it to, so a second sheet's page size wins "
                    "for both; a nested or sibling sheet must pass an empty "
                    "owns_page. page must be a4, a5 or letter and orientation "
                    "portrait or landscape. Any other value keeps A4 portrait "
                    "geometry on the box while @page emits the value you passed. It "
                    "publishes the printable area as --print-content-w and "
                    "--print-content-h, which the grid divides into cells that "
                    "cannot overflow the paper. fit and auto_print load "
                    "print-fit.js; without it, data-print-fit on a card clips "
                    "instead of shrinking the type. Theme tokens do not reach "
                    "inside it, because the print palette is fixed."
                ),
                parts=(
                    Part(
                        "c-n26.print.grid",
                        "n26/print/grid.html",
                        (
                            "Tiles children N-up as inline blocks, which is "
                            "what keeps a page break from cutting one in half."
                        ),
                    ),
                    Part(
                        "c-n26.print.card",
                        "n26/print/card.html",
                        (
                            "A unit kept on a single page: grid-cell width, "
                            "optional fixed height, and a footer on the bottom "
                            "edge."
                        ),
                    ),
                    Part(
                        "c-n26.print.statline",
                        "n26/print/statline.html",
                        (
                            "Characteristics in the book's two-row layout, with "
                            "Type and XP filling the last group."
                        ),
                    ),
                    Part(
                        "c-n26.print.table",
                        "n26/print/table.html",
                        (
                            "A long table whose head and foot repeat on every page "
                            "and whose rows never split."
                        ),
                    ),
                    Part(
                        "c-n26.print.weapons",
                        "n26/print/weapons.html",
                        (
                            "A card's weapons as one grouped print table, built "
                            "from the card's weapon columns."
                        ),
                    ),
                    Part(
                        "c-n26.print.columns",
                        "n26/print/columns.html",
                        (
                            "Columns side by side as flex, never CSS multicol, "
                            "which WebKit collapses when printing."
                        ),
                    ),
                    Part(
                        "c-n26.print.column",
                        "n26/print/column.html",
                        (
                            "A column, optionally spreading its children down the "
                            "full height."
                        ),
                    ),
                    Part(
                        "c-n26.print.entry",
                        "n26/print/entry.html",
                        (
                            "A labelled value, beside or above, laid out as one box "
                            "so no engine may split it."
                        ),
                    ),
                    Part(
                        "c-n26.print.field",
                        "n26/print/field.html",
                        (
                            "A labelled box to write in by hand, with whatever is "
                            "already known printed inside."
                        ),
                    ),
                    Part(
                        "c-n26.print.break",
                        "n26/print/break.html",
                        "An empty box that forces a page break after it.",
                    ),
                ),
            ),
            Component(
                slug="site-announcement",
                tag="c-n26.site.announcement",
                template="n26/site/announcement.html",
                summary="A bar across the top of the site, carrying one message.",
                notes=(
                    "It sits above the nav rather than inside it, so it pushes the "
                    "whole application down. tone is a data-tone attribute setting "
                    "the background, border, ink and icon together; pass "
                    'icon="none" to draw no icon, or any name from the icon '
                    "registry. A CTA needs both cta_text and cta_url. The action "
                    "slot holds extra controls, typically a form, and stays in "
                    "the server markup with the message. Dismissing hides the "
                    "bar for this visit. dismiss_url posts banner_id when the "
                    "server should remember that."
                ),
            ),
            Component(
                slug="site-nav",
                tag="c-n26.site.nav",
                template="n26/site/nav/index.html",
                react_adapters=("SiteNavAccount",),
                react_note=(
                    "SiteNavAccount shows the name and unread count inside the account button. "
                    "Cotton mounts the account-menu island, which owns the button and dropdown."
                ),
                summary=(
                    "The bar across the top of every page, and the drawer behind "
                    "its menu button."
                ),
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "The links appear only in the drawer, so the space beside the "
                    "brand holds the page's own name. heading "
                    "must be a slot, because a Django block inside a Cotton "
                    "attribute never runs. The default slot is drawn twice, once in "
                    "the drawer and once in a <noscript> strip: Alpine builds the "
                    "drawer from a <template>, so without script the panel does not "
                    "exist and the links would be nowhere. Pass :unread with the "
                    'colon, because written unread="{{ count }}" it arrives as the '
                    'string "0", which is truthy, and an empty inbox gets a badge.'
                ),
                parts=(
                    Part(
                        "c-n26.site.nav.gang",
                        "n26/site/nav/gang.html",
                        "A link to one of the signed-in user's gangs, in the drawer.",
                    ),
                ),
            ),
            Component(
                slug="site-edition-toggle",
                tag="c-n26.site.edition-toggle",
                template="n26/site/edition_toggle.html",
                summary=(
                    "A two-segment pill marking the current edition and linking to "
                    "the other."
                ),
                notes=(
                    "The filled segment is the edition this bar belongs to, and "
                    "the hollow one is a plain link to the other's front page, "
                    "so nothing toggles in place and no script is needed. The "
                    "N23 href must keep ?edition=n23, because a bare root link "
                    "redirects back here: the last edition is held in a cookie. "
                    "Draw it only for signed-in users, who can follow both links."
                ),
            ),
            Component(
                slug="site-footer",
                tag="c-n26.site.footer",
                template="n26/site/footer/index.html",
                summary=("The bottom of every page: a grid of link columns."),
                notes=(
                    "Put c-n26.site.footer.column children in the slot. app.css "
                    "sets three columns from 48rem, so the shape comes from the "
                    "grid rather than from anything the caller passes, and a "
                    "two-column footer still lines up with a three-column one. "
                    "It uses n26-site-container, the same measure as the nav "
                    "and the announcement, so the logos line up. Print CSS "
                    "hides it."
                ),
                parts=(
                    Part(
                        "c-n26.site.footer.column",
                        "n26/site/footer/column.html",
                        (
                            "A column: a heading over a list of links, or free "
                            "content instead of the list."
                        ),
                        required=True,
                    ),
                ),
            ),
            Component(
                slug="view-gang-sheet",
                full_width_preview=True,
                tag="c-n26.view.gang-sheet",
                template="n26/view/gang_sheet.html",
                summary="The gang screen: header, facts, stash and the model cards.",
                needs=(ALPINE, KIT_JS, FOCUS),
                react_note=(
                    "GangSheet uses Tabs for the roster and management cards, "
                    "GangFigures for balances and ModelCard for each member."
                ),
                notes=(
                    "Open on Roster. Show the available management cards as tabs "
                    "until a separate column fits. Pass panels in the saved order "
                    "and keep budget guidance above the tabs. "
                    "Use the actions slot for hiring. It moves into the roster before "
                    "the first hire. Pass activities_square only for the owner. Keep "
                    "the gang switcher in trailing so the heading reads as the gang name."
                ),
            ),
            Component(
                slug="campaign-description",
                full_width_preview=True,
                tag="c-n26.campaign-description",
                template="n26/campaign_description.html",
                summary="A compact campaign description with mobile disclosure and desktop popover.",
                notes="Use a unique panel_id when several descriptions share a page. Full rich text is sanitised in both views; browser-native disclosure and popover controls handle opening and closing.",
            ),
            Component(
                slug="view-campaign-sheet",
                full_width_preview=True,
                tag="c-n26.view.campaign-sheet",
                template="n26/view/campaign_sheet.html",
                summary=(
                    "The campaign screen: header, figures, gangs, assets, players, "
                    "battles and the log."
                ),
                needs=(ALPINE, KIT_JS, FOCUS),
                notes=(
                    "Metadata and a compact description lead the card grid. Gangs "
                    "span its width; Battles and Assets share a row on wide screens. "
                    "Players, battles and log arrive as declared markup slots. "
                    "The description opens inline on mobile and in a popover on "
                    "wider screens. Counter and label management lives on Edit campaign."
                ),
            ),
            Component(
                slug="view-model-edit",
                full_width_preview=True,
                tag="c-n26.view.model-edit",
                template="n26/view/model_edit.html",
                summary=(
                    "The Edit tab of a model's page: the card, the forms and the notes."
                ),
                needs=(ALPINE, KIT_JS, FOCUS, "n26/imagecrop.js", "Cropper.js"),
                notes=(
                    "The tabs come first, followed by the editable card and any "
                    "action panels. Each editor owns its fields and submit button. "
                    "Keep the editors beside the card in the document so replacing "
                    "the card preserves drafts. Set :htmx only on a page with the "
                    "matching dialog hosts."
                ),
            ),
            Component(
                slug="view-dashboard",
                full_width_preview=True,
                tag="c-n26.view.dashboard",
                template="n26/view/dashboard.html",
                summary=(
                    "The signed-in home screen: your gangs and campaigns, and what "
                    "changed."
                ),
                needs=(ALPINE, KIT_JS),
                notes=(
                    "The gangs and campaigns you own come first, then what has "
                    "changed since you last looked. Founding a gang is the only "
                    "primary button on the screen, since everything else reaches a "
                    "record that already exists. An empty gangs slot draws nothing, "
                    "while Campaigns and Content Packs fall back to "
                    "c-n26.coming-soon. default_tab is the open panel, which the "
                    "home page reads from ?tab=."
                ),
            ),
            Component(
                slug="view-fighter-hire",
                full_width_preview=True,
                tag="c-n26.view.fighter-hire",
                template="n26/view/fighter_hire.html",
                summary=(
                    "The hire screen: the gang's figures, any notice, and the list "
                    "of profiles."
                ),
                needs=(ALPINE, KIT_JS, COLLAPSE, FOCUS),
                notes=(
                    "There is no footer submit: every Hire button in the list "
                    "submits this form, carrying which profile or which option was "
                    "clicked, so passing submit_label would hire with no profile. "
                    "Naming is asked after the click, by c-n26.hire-dialog, rather "
                    "than above the list. A hire lands back here rather than on the "
                    "gang sheet, so the notice slot draws the confirmation beside "
                    "the list it was clicked in."
                ),
            ),
            Component(
                slug="view-create-gang",
                full_width_preview=True,
                tag="c-n26.view.create-gang",
                template="n26/view/create_gang.html",
                summary=(
                    "The founding form: name, gang type, and optional starting "
                    "credits and colour."
                ),
                notes=(
                    "The fields are split into required and optional groups, so a "
                    "user can stop after the required group and still create a "
                    "gang. Pass "
                    "gang_types yourself, because the radio cards do not read the "
                    "form field, and put the CSRF token in the default slot. Keep "
                    "the starting credits help text: blank means no limit, which an "
                    "empty number field otherwise reads as zero."
                ),
            ),
        ]
    )


def _index(entries: list[Component]) -> dict[str, Component]:
    index = {c.slug: c for c in entries}
    if len(index) != len(entries):
        raise ValueError("Duplicate component definition")
    if len(FAMILY_BY_SLUG) != sum(len(family.slugs) for family in FAMILIES):
        raise ValueError("A component can only appear in one family")
    if missing := index.keys() ^ FAMILY_BY_SLUG.keys():
        raise ValueError(
            f"Unmatched component definitions or family entries: {sorted(missing)}"
        )
    return index


BY_SLUG = _by_slug()
COMPONENTS = [c for family in FAMILIES for c in family.components]

# Prefer the component's own page over one that suggests it as an alternative.
REACT_COMPONENTS = {
    name: component for component in COMPONENTS for name in component.react_alternatives
} | {
    name: component
    for component in COMPONENTS
    for name in component.primary_react_names
}


def standalone_react_names() -> list[str]:
    return sorted(introspect.react_apis().keys() - REACT_COMPONENTS.keys())


def get(slug: str) -> Component | None:
    return BY_SLUG.get(slug)
