# Templates

## Design System

Before any non-trivial template work, load the `design-system` skill — it is the canonical
reference for components, colours, typography, spacing, buttons, tables, forms, page shells,
and inline action menus. The checks named in this file are catalogued in [docs/technical-design/rule-checks.md](../../../docs/technical-design/rule-checks.md).

- Spec: [docs/DESIGN-SYSTEM.md](../../../docs/DESIGN-SYSTEM.md)
- Live HTML reference: [core/debug/design_system.html](core/debug/design_system.html) — render at `/_debug/design-system/` to see real components in context
- Semantic colour vocabulary: [_tokens.scss](../static/core/scss/_tokens.scss)

Working rules:

- Extend `core/layouts/base.html` for full-page layouts and `core/layouts/page.html` for
  simple content pages. Don't roll a new top-level layout.
- **Use the cotton components in [gyrinx/templates/cotton/](../../../gyrinx/templates/cotton/)
  rather than hand-writing Bootstrap.** Read the component file first — each carries its
  props and traps in a comment block at the top.

  | Instead of | Use |
  | --- | --- |
  | `<button class="btn btn-primary btn-sm">` | `<c-btn variant="primary" size="sm">` |
  | `<span class="badge text-bg-warning">` | `<c-badge variant="warning">` / `state="injured"` |
  | `<div class="alert alert-danger alert-icon">` | `<c-callout variant="danger">` |
  | `<div class="border rounded p-3">` | `<c-box>` (`compact` for `p-2`) |
  | label + widget + help + errors by hand | `<c-form.field :field="form.x" />` |
  | `{% include "core/includes/back.html" %}` | `<c-back>` |
  | a `bg-body-tertiary rounded px-2 py-2 d-flex …` bar | `class="section-header"` |

  Raw `btn btn-*` should not appear outside `gyrinx/templates/cotton/` — that is what
  `python scripts/rule_checks.py raw-markup` counts
  (`scripts/rule_checks/baseline/raw-markup.json`). Within the library `cotton/btn.html` owns the
  variant classes (`cotton/form/stepper.html` still writes its own and could compose
  `<c-btn>`; `btn-close` in `cotton/callout.html` is Bootstrap's dismiss control).
- Reach for an existing snippet in `core/includes/` before writing new markup. The fighter
  card lives at [core/includes/fighter_card_content_inner.html](core/includes/fighter_card_content_inner.html).
- Keep template comments sparse. Markup is mostly self-explanatory, so comment only where
  the reason for something genuinely isn't visible — a non-obvious ordering constraint, a
  workaround, a rule that will look wrong to the next reader. Don't narrate what the markup
  already says.

### Component call sites: the mistakes that fail SILENTLY

Cotton renders something plausible, djlint lints it clean, and the page returns 200 with a
control that doesn't work — so none of these show up in manual testing. Static gates
(`python scripts/rule_checks.py cotton`, `test_cotton_call_site_gates.py`) catch them; don't work around
the gate, fix the call site.

- **A filter or expression inside a `:prop` resolves to nothing.** `:url="a|default:b"` and
  `:disabled="not can_roll"` both evaluate to empty — the second ships the control
  **enabled**. Use `url="{{ a|default:b }}"` / `disabled="{% if not can_roll %}1{% endif %}"`.
  A `:prop` may only be a bare dotted path or a Python literal (a constant, list, or dict).
  `python scripts/rule_checks.py cotton` rejects anything else on a call site.
  A `<c-vars>` default is Python, not a call site. Alpine `::attr` and `x-bind:` are not cotton props.
- **`{% firstof a b as name %}` stores rendered text.** `:prop="name"` looks like a
  bare path and passes a string, so a dataclass, form, or user arrives with no
  attributes and the page still returns 200. Repeat the whole component in
  `{% if %}` branches and pass each original dotted path. Rendered text uses
  `attr="{{ name }}"` without the colon. `python scripts/rule_checks.py cotton` rejects the
  colon form.
- **A `{% if %}` in attribute position renders as literal text**, and the browser parses the
  braces as junk attributes. `<c-btn {% if x %}disabled{% endif %}>` ships enabled.
- **A `{% block %}` inside a component attribute is its own template.** A child
  template's block of the same name leaves the default in place, and an empty
  block renders nothing. Put the block in `<c-slot>`.
  `python scripts/rule_checks.py cotton` rejects it. `{% blocktrans %}` and
  `{% blocktranslate %}` stay valid in a quoted value. A `{% block %}` inside
  `{% verbatim %}` stays text.
- **`:disabled="False"` still disables the control.** HTML boolean attributes are live
  when present. `c-btn` declares `disabled` and only emits the attribute when truthy.
  Kit buttons that passthrough `{{ attrs }}` (including `<c-ui.button>`) need `:attrs`
  with `{'disabled': True}` or `{}`. Never interpolate `disabled="{{ flag }}"`.
- **A `:prop` the component doesn't declare skips escaping** — undeclared attributes go out
  through `{{ attrs }}`, which is `mark_safe`'d, so `:id="value"` is an injection hole.
- **A form passed without the colon is stringified.** `field="{{ form.x }}"` renders the
  widget to HTML; every `field.*` lookup then resolves to nothing and the field ships with
  no label, no help text and **no errors**. Always `:field="form.x"`.
- **Close `{#` on the same line.** Django renders the text when `#}` is
  missing or on a later line. Longer notes use `{% comment %}`.
  `python scripts/rule_checks.py hash-comment` fails an unclosed `{#` in
  HTML under `gyrinx/`, `n23/`, and `n26/`, and a cross-line `{# #}` in
  the Cotton directories djlint skips. djlint D058 covers that cross-line
  span elsewhere. A `{#` inside `{% comment %}` does not render, and the
  check leaves it.
- **Inline Cotton component files stay dense.** `python scripts/rule_checks.py cotton-newline`
  fails when a file in `gyrinx/templates/cotton/` ends with a newline, and when an N26
  component whose comment says "This renders inline" does. django-cotton emits that byte
  as a space. Block components under `n26/core/templates/cotton/` may keep the newline.
  djlint and `end-of-file-fixer` exclude both directories, so do not reformat those files.
- Mobile-first; responsive utilities scale up. Left-aligned content typically `col-12 col-xl-6`.
- Feedback goes in `<c-callout>`; neutral grouped content goes in `<c-box>`. Don't reach for
  `alert` classes or hand-write a bordered box. A colour `alert-*` needs `alert-icon`
  (`python scripts/rule_checks.py alert-icon`). Bootstrap `card` stays reserved for fighter
  grids and equipment categories.
- A new `|safe` fails the `safe` rule (`python scripts/rule_checks.py`). Use
  `safe_rich_text`, which returns a safe string, or leave the value auto-escaped.
  Current calls are listed in `scripts/rule_checks/baseline/safe.json`.
- **No client-side form mutation.** Variant pickers (kind/mode switches that
  change which fields are visible, which options a `<select>` has, or which
  fields are required) are server-rendered `<a>` links pointing at the same
  view with the new state in the query string. The page reloads and the
  server returns the correct form. JS is only for enhancements that fail
  gracefully. See the "URL-Driven UI" section in
  `.agents/skills/gyrinx-conventions/SKILL.md`, and `house_rule_form.html` /
  `add_house_rule` view for the canonical example.

## Microcopy Guidelines

The canonical rules live in the `microcopy` skill
(`.agents/skills/microcopy/SKILL.md`) — load it before writing or editing any
user-facing string. Two notes specific to this tree:

- **Casing: sentence case throughout, domain nouns lowercase.** "Add a gang to
  this campaign", not "Add a Gang to this Campaign". An older rule here
  title-cased domain nouns (Gang, Campaign, Asset…) and much existing n23 copy
  still follows it; the lowercase rule wins for any string you add or touch.
  Do not sweep untouched copy.
- Arrow icons go after text for forward actions ("Next →") and before text for
  back actions ("← Back").
