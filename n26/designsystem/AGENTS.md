# N26 design system gallery

The component gallery at `/n26/design/`. It documents the components
but defines none of them; they live in `n26/core/templates/cotton/`.
The gallery follows two principles:

1. **A demo shows the source of the template it rendered.** A demo page
   renders a template *and* prints that template's source, so there is
   no second copy to fall out of date.
2. **Props and documentation are read from the component.** A
   component's props are parsed at runtime from its own `<c-vars>`
   block; its documentation panel is its own leading `{% comment %}`
   block. `python scripts/rule_checks.py cotton-comment` requires that
   block at the top of the component file. The catalog never restates
   props.

Read `demos.py` (a hundred lines) first, then `introspect.py`.

## Gallery page structure

Top-level gallery destinations extend `designsystem/page.html`. Pass the page
key to `_base_context`; `pages.py` supplies the sidebar label, title and short
introduction from the same entry. The shared template owns the page header,
content width and header-to-workspace spacing. Keep the body suited to its
task, such as a token table or print controls, without adding a second title
or another introductory block. Review the shell as well as its examples.

## Adding or changing a component

1. Write the cotton template in `n26/core/templates/cotton/n26/` (or a
   directory with `index.html` plus part templates). The gallery reads
   `<c-vars>` for the prop table and the leading `{% comment %}` for
   the documentation panel. `python scripts/rule_checks.py cotton-comment`
   checks that comment. (A few existing tiny components skip `<c-vars>`;
   don't copy that.)
2. Define the `Component` in `catalog.py` and list its slug once in
   the closest `Family` within a `Level`. Families set the reading order.
   For Compositions choose Controls for a cluster of actions, Summaries
   for related facts or Panels for a complete section, then the family
   that matches the task. Use `full_width_preview=True` when the example
   needs the whole viewport. Include the slug, tag,
   template path, summary, notes, `Part(...)` entries for
   subcomponents, `needs=(…)` for runtime dependencies. Do not restate
   props here. `python scripts/rule_checks.py gallery-template` checks
   that each non-empty `template` names a file under
   `n26/core/templates/cotton/` (including `cotton/ui/`) or the installed
   django-cotton-ui `templates/cotton/ui/` tree. An empty path is not a
   file check.
3. Create `templates/designsystem/demos/<slug>/` with at least one demo
   file. `python scripts/rule_checks.py gallery-demos` checks the
   directory against the catalog slug and the filename (Demo files).
   `demos/refinement/` is not a catalog component: `refinement.py`
   loads it with `demos_for("refinement")`.
4. If the component takes domain objects, add fixed sample data to
   `sampledata.py` — real dataclasses built by the real functions, no
   database (the gallery must render on an empty database).
5. Add shared data to `_samples()` in `views.py`. The first demo appears
   beside related components at `/n26/design/gallery/?level=primitives`
   (use the appropriate level). Open `?component=button` to compare every
   variant. Check both the grid and the full-width example.
6. List matching UI exports in `react_adapters` on the component. Use
   `react_alternatives` when the contract differs, and `react_note` for the
   difference a caller needs to know. The gallery reads mount names from
   templates and TypeScript declarations from the frontend build. Check
   `/n26/design/react/ui/` for exports without a Cotton entry.
7. The gallery shows React first where it has an example. When React
   supports the same design, add a default-exported example
   with no props in `n26/frontend/islands/gallery-examples/<slug>/<demo>.tsx`.
   Match the Cotton content and state. For example, `button/10-variants.html`
   pairs with `button/variants.tsx`. The gallery runs and displays that file.
   Inspect `/n26/design/gallery/?component=button&compare=1` in both themes.
   For a React interaction without a matching Cotton example, number
   the TSX file instead, as in `search-bar/05-live-filter.tsx`. The number
   orders it alongside the template demos. The gallery shows the React
   source and offers comparisons only for real pairs.

## Demo files

```
{# title: Solid and pill #}
{# note: solid and pill are both values of variant, so a badge cannot be both. #}
{# layout: col #}
<c-ui.badge variant="solid" color="green">solid</c-ui.badge>
```

- Name the file `NN-name.html`. `demos.py` sorts filenames for display
  order and strips the leading digits for the slug, so the prefix is two
  digits. Two files in one directory that strip to the same slug share
  `id="demo-{slug}"`. `python scripts/rule_checks.py gallery-demos`
  rejects any other `.html` name, and that repeated slug, including under
  `demos/refinement/`.
- Metadata is a leading run of `{# key: value #}` comments.
  `python scripts/rule_checks.py gallery-meta` rejects any other leading
  `{# #}`, including a key other than `title`, `note`, or `layout`.
  `demos.py` stops on that line, drops later metadata, and shows the
  comment in the demo source. `layout` is `row`, `col`, or `full`
  (omit it for the row default); another value leaves the canvas without
  the flex classes and without the plain full canvas.
- The body is a copy-pasteable fragment.
  `python scripts/rule_checks.py gallery-extends` rejects `{% extends %}`:
  the gallery includes the file, and that tag replaces the demo with a
  full page. Leave out wrapper markup a call site wouldn't have.
- One demo per axis of variation. `demos/badge/` is the shape to copy
  for a primitive; `demos/action-links/` for a composition;
  `demos/view-gang-sheet/` for a whole screen.
- Prefer rendering from a library or registry over writing instances
  out — the icon demo searches the installed library, so dependency
  updates appear without the demo going stale.

## The `notes` field

Write every catalogue surface as technical reference:

- A level blurb tells the reader when to use it in one short sentence.
- A component summary is one short sentence saying what the component renders
  and its purpose. It stands alone under the component tag; do not make it a
  slogan or an inventory of prop values.
- A part summary says what the subcomponent renders and its role inside the
  parent.
- `notes` explain when to use the component, the important configuration
  choices, and call-site facts the prop table cannot show: silent failure
  modes, required companions, cross-file couplings and rendering switches.

Keep `notes` to one short paragraph. Put the caller's decision first, then the
constraints. Name props and companion components exactly. State observable
behaviour rather than design rationale or history. A component with nothing
beyond its summary, source documentation and prop table has no notes.

## Traps

- An undeclared prop still renders a soft fallback, not an error.
  After any change, load the component's gallery page and check the
  props table and demos actually appear.
- A demo that raises takes the whole component page down with it.
- Print styling has its own rules: read the header comment in
  `assets/print.css` before touching anything print-shaped, and use
  `printlab` (every control is a query parameter) to test it.
  None of `sampledata`, `printlab`, or the token pages duplicate values
  defined elsewhere: tokens are read from the browser at render time,
  and printlab's geometry is read from the stylesheet.
- The gallery depends on `n26.core`; core must never import the
  gallery.

## Comments

A comment states a constraint, an invariant, or a consequence the code
cannot show — briefly, in plain words. It must make sense to a reader
who has never seen any earlier version of this code: no people, no
tickets or PRs, no changelog narration.

Close `{#` on the same line. Django renders the text when `#}` is
missing or on a later line.
`python scripts/rule_checks.py hash-comment` fails an unclosed `{#` in
HTML under `gyrinx/`, `n23/`, and `n26/`, and a cross-line `{# #}` in
the Cotton directories djlint skips. A `{#` inside `{% comment %}`
does not render, and that check leaves it. Longer prose uses
`{% comment %}`.

A component's leading `{% comment %}` block is its gallery description:
first line `<c-tag> — one-sentence summary.`, then only sentences that
state a constraint or trap. Three to eight lines is the normal size;
design rationale and history belong in `n26/design/` docs, not here.
