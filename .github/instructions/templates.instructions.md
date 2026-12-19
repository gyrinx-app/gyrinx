---
applyTo: "**/*.html"
---

# Reviewing Django templates

For `n26/`, use its Tailwind/Cotton design system and React-island guidance in
`.agents/skills/n26-react/SKILL.md`. The Bootstrap and no-client-mutation rules
below apply to N23. N26 islands own their DOM exclusively, accept props through
`react_island`, and must not contain Alpine or htmx directives. Static N26
templates still use `<c-n26.*>` and `<c-ui.*>` components.

## Prefer the cotton components

UI primitives live in `gyrinx/templates/cotton/` and are invoked as HTML tags. Read
the component file before commenting on a call site — each one carries its props
and traps in a comment block at the top.

| Instead of | Use |
| --- | --- |
| `<button class="btn btn-primary btn-sm">` | `<c-btn variant="primary" size="sm">` |
| `<span class="badge text-bg-warning">` | `<c-badge variant="warning">` or `state="injured"` |
| `<div class="alert alert-danger alert-icon">` | `<c-callout variant="danger">` |
| `<div class="border rounded p-3">` | `<c-box>` (`compact` for `p-2`) |
| label + widget + help + errors by hand | `<c-form.field :field="form.x" />` |
| `{% include "core/includes/back.html" %}` | `<c-back>` |
| a `bg-body-tertiary rounded px-2 py-2 d-flex …` bar | `class="section-header"` |

Adding raw markup for one of these patterns should be questioned — the
`rule-checks` hook (`python scripts/rule_checks.py raw-markup`) fails the build when the count rises. Converting nearby
markup while editing a template is welcome but not mandatory.

Raw `btn btn-*` should not appear outside `gyrinx/templates/cotton/` — that is exactly
what the ratchet counts. Inside the library, `cotton/btn.html` owns the variant classes;
`cotton/form/stepper.html` still writes its own and could compose `<c-btn>` instead, and
the `btn-close` in `cotton/callout.html` is Bootstrap's dismiss control, not a variant.

## Component call-site mistakes that fail SILENTLY

These are the reason the static gates exist. In every case cotton renders something
plausible, djlint lints it clean and the page returns 200 with a control that does
not work — so they will not show up in manual testing.

- **A filter or expression inside a `:prop` resolves to nothing.**
  `:url="a|default:b"` and `:disabled="not can_roll"` both silently evaluate to
  empty — the second ships the control **enabled**. Use interpolation instead:
  `url="{{ a|default:b }}"`, `disabled="{% if not can_roll %}1{% endif %}"`.
  A `:prop` may only be a bare dotted path.
- **`{% firstof a b as name %}` stores rendered text.** `:prop="name"` looks like
  a bare path and passes a string, so a dataclass, form, or user arrives with
  no attributes and the page still returns 200. Repeat the whole component in
  `{% if %}` branches and pass each original dotted path. Rendered text uses
  `attr="{{ name }}"` without the colon. `python scripts/rule_checks.py cotton` rejects the
  colon form.
- **A `{% if %}` in attribute position renders as literal text.**
  `<c-btn {% if x %}disabled{% endif %}>` does not error; the braces land in the
  markup as junk attributes and the control ships enabled.
- **A `{% block %}` inside a component attribute is its own template.** A child
  template's block of the same name leaves the default in place, and an empty
  block renders nothing. Put the block in `<c-slot>`.
  `python scripts/rule_checks.py cotton` rejects it. `{% blocktrans %}` and
  `{% blocktranslate %}` stay valid in a quoted value. A `{% block %}` inside
  `{% verbatim %}` stays text.
- **`:disabled="False"` still disables the control.** HTML boolean attributes
  are live when present. Do not interpolate `disabled="{{ flag }}"`. For kit
  controls that passthrough `{{ attrs }}` (including `<c-ui.button>`), pass
  `:attrs` with `{'disabled': True}` or `{}`. `python scripts/rule_checks.py cotton` scans
  N26 as well as N23.
- **A `:prop` the component does not declare skips escaping.** Undeclared
  attributes go out through `{{ attrs }}`, which is `mark_safe`'d — `:id="value"`
  is an attribute-injection hole. Declared props are autoescaped and safe.
- **A form object passed without the colon is stringified.** `field="{{ form.x }}"`
  renders the widget to HTML, after which every `field.*` lookup resolves to
  nothing and the field ships with no label, no help text and **no errors**. Always
  `:field="form.x"`.

## Other template rules

- **Close `{#` on the same line.** Django renders the text when `#}` is
  missing or on a later line. Longer notes use `{% comment %}`.
  `python scripts/rule_checks.py hash-comment` fails an unclosed `{#` in
  HTML under `gyrinx/`, `n23/`, and `n26/`, and a cross-line `{# #}` in
  the Cotton directories djlint skips. djlint D058 covers that cross-line
  span elsewhere. A `{#` inside `{% comment %}` does not render, and the
  check leaves it.
- **Inline Cotton component files stay dense.**
  `python scripts/rule_checks.py cotton-newline` fails when a file in
  `gyrinx/templates/cotton/` ends with a newline, and when an N26 component
  whose comment says "This renders inline" does. django-cotton emits that
  byte as a space. Block components under `n26/core/templates/cotton/` may
  keep the newline. Both directories are excluded from djlint and
  `end-of-file-fixer`; do not suggest reformatting those files.
- **No client-side form mutation.** Variant pickers are server-rendered links with
  the state in the query string, not JS that rewrites the form.
- **A new `|safe` fails `safe`.** `python scripts/rule_checks.py` keeps the
  calls in `scripts/rule_checks/baseline/safe.json`. Use `safe_rich_text` or
  auto-escaping.
- One `<h1>` per page; heading levels do not skip. Use `.h3`/`.h5` to change size.
- **Icons use one hyphenated Bootstrap Icons class** (`bi-pencil`). The
  icon font reads that class on its own; `bi` plus `bi-pencil` is the old
  two-class form. `bi-check-circle` and `bi-plus-circle` are removed;
  save and add use `bi-check-lg` and `bi-plus-lg`.
  `python scripts/rule_checks.py icon-class` rejects `bi bi-` and those
  removed names inside a `class` attribute in HTML under `gyrinx/`,
  `n23/`, and `n26/`. Prose, `<code>`, and comments are not that
  attribute. Decorative icons need `aria-hidden="true"`. Icon-only
  controls need an accessible name.
- **Badges use `text-bg-*`.** `bg-*` alone sets the background and leaves
  the text colour, so the badge fails dark-mode contrast.
  `python scripts/rule_checks.py badge-class` rejects a colour `bg-*`
  token beside `badge` in a `class` attribute in HTML under `gyrinx/`,
  `n23/`, and `n26/`. `text-bg-*` stays. `bg-opacity-*`, `bg-transparent`,
  `bg-body*`, and `bg-gradient` are not colour utilities.
- **Compact text uses `fs-7`.** Bootstrap `.small` is `0.875em`; screen
  `fs-7` is `$font-size-base * 0.9`.
  `python scripts/rule_checks.py small-class` rejects a `small` token in a
  `class` attribute where that sheet is loaded: HTML under `n23/`,
  `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and
  `gyrinx/pages/templates/pages/`. N26 and the flatpage shell are Tailwind
  (`text-xs`); `fs-7` is not a Tailwind utility. An `{% extends %}` of
  `account/` or `admin/` is that shell or Django admin, so the page is
  not scanned. `gyrinx/templates/500.html` loads Bootstrap from a CDN, which has
  no `fs-7`. `<small>`, `btn-sm`, and `form-control-sm` are other tokens.
  The design-system comparison row stays.
- **Colour alerts use `alert-icon`.** `.alert-icon` pins the icon and lets
  the body wrap beside it.
  `python scripts/rule_checks.py alert-icon` rejects a colour `alert-*`
  that omits `alert-icon` in a `class` attribute where that sheet is
  loaded: HTML under `n23/`, `gyrinx/templates/cotton/`,
  `gyrinx/templates/platform/includes/`, and
  `gyrinx/pages/templates/pages/`. N26 uses `c-ui.alert` and is not
  scanned. An `{% extends %}` of `account/` or `admin/` is not scanned.
  `gyrinx/templates/500.html` loads Bootstrap from a CDN, which has no
  `.alert-icon`. `site_banner.html` keeps its own `hstack` row.
  `alert-dismissible` is not a colour. Prefer `<c-callout>`.
- **Hardcoded colours are never used.** Use SCSS vars or Bootstrap
  classes. `python scripts/rule_checks.py inline-colour` rejects a
  hardcoded `color`, `background`, or `background-color` in a `style`
  attribute where that sheet is loaded: HTML under `n23/`,
  `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and
  `gyrinx/pages/templates/pages/`. A value that contains `{{` is a data
  colour and stays. N26 is Tailwind and is not scanned. An
  `{% extends %}` of `account/` or `admin/` is not scanned.
  `gyrinx/templates/500.html` loads Bootstrap from a CDN. The print-lab
  debug pages keep the classic sheet paper and ink. `background-image`,
  `border-color`, `font-size`, `margin`, and `padding` are other
  properties.
- **De-emphasised text uses `text-secondary`.** Bootstrap `.text-muted` is
  the deprecated utility `var(--bs-secondary-color)`. On the screen sheet
  that variable is `lighten($secondary, 15%)` in light mode.
  `.text-secondary` is the theme secondary colour; dark mode restyles it
  to the same lightened value.
  `python scripts/rule_checks.py muted-class` rejects a `text-muted` token
  in a `class` attribute where that sheet is loaded: HTML under `n23/`,
  `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and
  `gyrinx/pages/templates/pages/`. N26 `text-muted` is the Tailwind colour
  from `--color-muted` and is not scanned. The flatpage shell, account
  pages, allauth elements, `gyrinx/templates/platform/` outside
  `includes/`, `gyrinx/templates/errors/`, and `404.html` load that
  Tailwind sheet. An `{% extends %}` of `account/` or `admin/` is not
  scanned. `gyrinx/templates/500.html` is stock Bootstrap from a CDN.
  `text-muted-extra` is another token. The struck-through word on the
  design-system page is prose.
