# N26 templates and Cotton components

Load the `design-system`, `microcopy` and `n26-react` skills before changing an
interactive template. The component gallery instructions live in
[`../../designsystem/AGENTS.md`](../../designsystem/AGENTS.md).

Multi-step forms use the shared flow-progress pattern and distinct URLs for each
step. React navigation must preserve browser Back/Forward and refresh/direct
entry, retaining unsaved drafts between steps. Do not replace navigation with a
local step counter unless the interaction has a documented exception.

## Template layout

- `n26/…` contains pages and layouts.
- `cotton/n26/…` contains edition components used as `<c-n26.foo>`. A directory
  is a namespace: `record_table/index.html` is `<c-n26.record-table>`, while
  `gang_row.html` beside it is `<c-n26.record-table.gang-row>`.
- `cotton/ui/…` contains deliberate overrides of installed kit components.
  Reordering `INSTALLED_APPS` so `django_cotton_ui` comes first silently
  reverts the overrides.
  `python scripts/rule_checks.py n26-apps` checks that order.
- Reverse an N23 URL only for account or site concerns.
  `python scripts/rule_checks.py n26-n23-routes` rejects any other
  `core:` or `content:` name in these templates.
- Load a platform tag library only for account or site concerns.
  `python scripts/rule_checks.py n26-n23-tags` rejects `custom_tags`
  and `color_tags`. Those are N23 libraries. `custom_tags` re-exports
  the platform tags, so a copied N23 load still renders.

## Component contract

- Open with a `{% comment %}` block the gallery can read: the tag, an
  example, the reason, and the props.
  `python scripts/rule_checks.py cotton-comment` requires that block at
  the top of each file here. Leading whitespace and `{% load %}` may
  come first. `{% comment "…" %}` and `{%- comment %}` are not that block.
- An inline component says "This renders inline" in that comment.
  `python scripts/rule_checks.py cotton-newline` fails when that file, or
  any file in `gyrinx/templates/cotton/`, ends with a newline. django-cotton
  emits the byte as a space. A block component in this directory may end
  with a newline. djlint and `end-of-file-fixer` exclude the directory.
- New components must declare every public prop in `<c-vars>`. Include
  `class=""` and pass it through. The gallery reads the comment and `<c-vars>`
  block to build its documentation.
- Register each new or renamed component in `n26/designsystem/catalog.py` and
  add `demos/<slug>/`. `python scripts/rule_checks.py gallery-demos` checks
  the directory name.
- Use `<c-n26.icon>` for new or edited general-purpose interface icons. Choose
  a Lucide name from `/n26/design/c/icon/`; add `label` when adjacent text does
  not explain the icon. Bespoke edition marks and data illustrations may use
  their own SVG. `core/brand_icons.py` remains the exception for brand marks.

## Silent Cotton failures

- A `{% block %}` inside a component attribute is compiled as its own
  template. A child template's block of the same name leaves the default
  in place, and an empty block renders nothing. Put the block in `<c-slot>`.
  `python scripts/rule_checks.py cotton` rejects it. `{% blocktrans %}` and
  `{% blocktranslate %}` stay valid in a quoted value. A `{% block %}` inside
  `{% verbatim %}` stays text.
- Write `&amp;`, not `&`, in attributes.
- Pass form fields as `:field="form.x"`. `python scripts/rule_checks.py cotton` scans N26.
- A `:prop` is a bare dotted path or a Python literal (a constant, list,
  or dict — cotton evaluates those). `python scripts/rule_checks.py cotton`
  rejects anything else on a call site, including a filter (`|`), a
  comparison, or `not` / `and` / `or`. Cotton looks a name up, so the
  expression arrives empty and the page still returns 200. Compute it
  in the view. `:disabled="True"` is a static off-state only on
  components that declare the prop. A `<c-vars>` default is Python, not
  a call site. Alpine `::attr` and `x-bind:` are not cotton props.
- `{% firstof a b as name %}` stores rendered text. `:prop="name"` passes that
  string, so a dataclass, form, or user arrives with no attributes and the page
  still returns 200. Repeat the component in `{% if %}` branches and pass each
  original dotted path. Rendered text uses `attr="{{ name }}"` without the
  colon. `python scripts/rule_checks.py cotton` rejects the colon form.
- `<c-n26.share url="{{ share_url }}">` keeps a query string's `&`. Cotton
  hands the component an escaped string, and `share_props` decodes it once
  before the island JSON. `:url="share_url"` passes the Python string through
  and is left unchanged. Do not decode the URL again in the template.
- A `{% if %}` inside a `<c-...>` opening tag is not parsed. Cotton emits the
  source as junk attributes. Do not write `{% if %}` there to toggle `disabled`.
- HTML boolean attributes are live when present. `:disabled="False"` still
  disables the control. For kit controls that dump extras through `{{ attrs }}`
  (including `<c-ui.button>`), pass `:attrs` with `{'disabled': True}` or `{}`.
  A static off control is the bare HTML attribute `disabled`.
- Declare `class` in `<c-vars>` before passing it. An undeclared `class` can
  produce a second attribute that the browser drops with the component styles.
- `python scripts/rule_checks.py cotton` rejects a `{# #}`, `{% comment %}`,
  or `<!-- -->` inside `<c-vars>` when it contains a quote, an apostrophe, or
  an angle bracket. Those characters can make the tokenizer drop later
  declarations and render the component empty.
- Close `{#` on the same line. Django renders the text when `#}` is
  missing or on a later line. Longer notes use `{% comment %}`.
  `python scripts/rule_checks.py hash-comment` fails an unclosed `{#` in
  HTML under `gyrinx/`, `n23/`, and `n26/`, and a cross-line `{# #}` in
  the Cotton directories djlint skips. djlint D058 covers that cross-line
  span elsewhere. A `{#` inside `{% comment %}` does not render, and the
  check leaves it.
