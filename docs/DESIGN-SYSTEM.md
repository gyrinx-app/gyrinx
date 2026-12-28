# Gyrinx Design System

## Updates

| Date | Change |
|------|--------|
| 2026-03-28 | Initial spec: principles, colour, typography, spacing, icons, containers, feedback, buttons, tables, forms, page shells, empty states |
| 2026-03-28 | v2: Remove `bi-plus-circle`/`bi-check-circle` — use `bi-plus-lg` and `bi-check-lg` only. Button colours: `btn-success` for create/confirm, `btn-primary` for navigation/open. Section header bar now includes padded inner content. Alert heading uses body font size. Unify list/detail page shells. Add search pattern, list header, campaign info columns. |
| 2026-07-24 | Section header actions: a `.section-actions` row with `·` between items. Links to a management page are `bi-pencil` + the noun ("Attributes"), not "Manage Attributes →". |
| 2026-09-12 | Flat page (help) headings: weight and colour per level inside `.flatpage-content` (bold gold h2, emphasis-grey h3/h4), no underline on heading anchors, optional contents block. |
| 2026-09-13 | Flat page h4 and below take their own mid-grey (`--gy-flatpage-h4-color`) so prominence falls at every level. Flat page options gain an Introduction, rendered above the contents block. |
| 2026-09-20 | Default flatpages separate the title and top-level h2 sections with neutral rules, and use the accessible amber text token for h4 headings. |

---

## Principles

1. **Dense over spacious** — show more data per screen. Use `fs-7` for data tables, compact spacing. Gang rosters must fit on one screen.
2. **Colour for state only** — the UI is neutral grey. Colour signals state (injured=warning, dead=danger, active=success) or action type. Never decorative.
3. **Mobile-first** — design at 375px, enhance at `md`/`lg`/`xl`. Players check gangs on phones at the table.
4. **Server-rendered** — full-page loads, Django templates, standard form POST. No client-side state.
5. **Bootstrap vocabulary** — use Bootstrap classes as the primary language. Custom classes only for gaps Bootstrap can't fill.
6. **Semantic HTML** — every page has one `<h1>`. Heading levels never skip. Use `.h3`/`.h5` classes to override visual size.
7. **Consistent state colours** — active=success, injured/captured=warning, dead=danger. No exceptions.

---

## Colour

### Palette (SCSS overrides in `styles.scss`)

| Name | Hex | Bootstrap var | Role |
|------|-----|--------------|------|
| Primary | `#0771ea` | `$blue` | Navigation, opening actions, XP/credits badges |
| Success | `#1a7b49` | `$green` | Active state, create/confirm/save actions |
| Danger | `#cb2b48` | `$red` | Dead state, errors, destructive actions |
| Warning | `#e8a10a` | `$yellow` | Injured/captured, stat highlights |
| Info | `#10bdd3` | `$cyan` | Informational callouts |

### Rules

| What | Use | Don't use |
|------|-----|-----------|
| De-emphasised text | `text-secondary` | ~~`text-muted`~~ (deprecated) |
| Badges | `text-bg-primary`, `text-bg-secondary`, etc. | ~~`bg-primary`~~ |
| Links: edit/reset | `link-secondary` | |
| Links: delete/archive | `link-danger` | |
| Links: add/create | `link-primary` | |
| Hardcoded colours | Never. Use SCSS vars or Bootstrap classes. | |

Hardcoded colours are never used. `python scripts/rule_checks.py inline-colour` rejects a hardcoded `color`, `background`, or `background-color` in a `style` attribute where the Gyrinx Bootstrap sheet is loaded (`n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`). A declaration whose value contains `{{` is a gang, campaign, or palette colour from data and stays. N26 is Tailwind and is not scanned. A page that extends `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` loads stock Bootstrap from a CDN and is not scanned. The print-lab debug pages keep the classic sheet paper and ink.

`bg-*` alone on a badge fails dark-mode contrast. `text-bg-*` sets the text colour with the background. `python scripts/rule_checks.py badge-class` rejects a colour `bg-*` token beside `badge`.

De-emphasised text is `text-secondary`. `python scripts/rule_checks.py muted-class` rejects a `text-muted` token in a `class` attribute where the Gyrinx Bootstrap sheet is loaded (`n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`). N26 `text-muted` is a Tailwind colour (`--color-muted`) and is not scanned. The flatpage shell, the account layout, allauth elements, and the platform error pages load that Tailwind sheet. A page that extends `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` loads stock Bootstrap from a CDN and is not scanned. The design-system table writes `text-muted` as struck-through prose.

---

## Typography

### Font

`mynor-variable` with system fallbacks. Base size: `0.875rem` (14px) on screen, `1rem` on print.

### Scale

| Name | Size | Class | Use for |
|------|------|-------|---------|
| Page title (index) | 2.19rem | `h1` | Index page titles |
| Page title (sub) | 1.53rem | `h1.h3` | Edit forms, sub-page titles |
| Section | 1rem | `h2.h5` | Section headings |
| Body | 0.875rem | (default) | Everything |
| Compact | 0.79rem | `fs-7` | Stats, weapons, tabs, metadata |

**`fs-7` is canonical for small text.** `python scripts/rule_checks.py small-class` rejects a `small` class token where the Gyrinx Bootstrap sheet is loaded (`n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`). Bootstrap `.small` is `0.875em`; screen `fs-7` is `$font-size-base * 0.9` (`0.7875rem`). N26 and the flatpage shell are Tailwind and are not scanned. A page that extends `account/` or `admin/` is not scanned. The design-system page keeps one `small` sample so the two sizes can be measured.

### Heading hierarchy

Every page: one `<h1>`. Index pages use full `<h1>`. Sub-pages use `<h1 class="h3">`. Sections use `<h2 class="h5 mb-0">`. Card headers use `<h3 class="h5 mb-0">`.

### Flat pages and Help

Default flatpages use a platform-owned shell built from the n26 design system.
The shared header reflects the reader's remembered edition. Custom flatpage
templates retain their own shell.

Default flatpages use three columns on wide screens: a 14rem navigation tree,
a flexible article, and a 12rem **On this page** list. The layout shares the
navbar's outer edges. At tablet widths the Help
tree stays on the left and the page contents move into a popover. On phones,
a compact row above the breadcrumbs and title holds the menu icon for the
**Help & documentation** drawer and an underlined **On this page** popover control.
Both controls have native disclosure fallbacks when JavaScript is disabled.
On phones, that row sticks under the site header while scrolling, and heading
scroll-margin clears both the header and the row.

The navigation tree lists accessible top-level pages, including Help with both
editions beneath it. It expands the current
page's ancestors and marks the current page. A missing or inaccessible ancestor
omits its branch from navigation; direct page access still follows the page's
own visibility rules.

Article text uses n26 rich-text typography: body text at 1rem, h2 at 1.4em and
h3 at 1.15em. A top-level h2 that follows earlier article content begins a new
section with a neutral divider. H4 stays at body size with increased weight and
the accessible amber text token; lower headings use the neutral text scale.
Page titles and article h1 headings use medium weight (500).
Heading links retain fragment URLs and scroll clear of the sticky header.

The page contents appear automatically when the article has at least two h2 or
h3 headings. Deeper headings retain permalinks but are omitted from the contents.
The old **Show contents** field remains in the database for compatibility and is
hidden from the admin. It does not affect the default template.

The **Introduction** remains a separate rich-text field above the article.
Stored introduction and article HTML are sanitised before display. The article's
heading IDs are generated from their text, with suffixes for collisions.

See `/help/` for the page layout and `/n26/design/c/popover/` for the shared
popover component. The legacy `.flatpage-content` Bootstrap rules remain only
for custom templates using the older rendering tags.

### Caps label

`.caps-label` — small, uppercase, semibold, tracked. For section sub-headers and metadata labels. Never manually compose with `text-uppercase text-secondary fw-light`.

---

## Spacing

Bootstrap's default scale (0-5) unmodified.

### Page-level gaps

| Page type | Gap | Examples |
|-----------|-----|---------|
| Form/edit | `gap-3` (1rem) | fighter-edit, list-edit |
| Index/listing | `gap-4` (1.5rem) | lists, campaigns |
| Detail | `gap-4` (1.5rem) | list detail, campaign detail |

### Common patterns

- Form fields: `vstack gap-3`
- Button row below form: `div.mt-3`
- Section heading in bar: `mb-0` (bar padding provides space)
- Standalone section heading: `mb-2`

---

## Icons

Bootstrap Icons only. **Hyphenated format**: `bi-pencil` not `bi bi-pencil`.

### Key icons

| Concept | Icon | Notes |
|---------|------|-------|
| Add | `bi-plus-lg` | All add actions (top-level and contextual) |
| Edit | `bi-pencil` | |
| Delete | `bi-trash` | |
| Back | `bi-chevron-left` | |
| Search | `bi-search` | |
| Warning | `bi-exclamation-triangle` | Errors and warnings |
| Info | `bi-info-circle` | |
| Save/confirm | `bi-check-lg` | All save/confirm/create buttons |
| More options | `bi-three-dots-vertical` | |
| Content pack | `bi-box-seam` | |
| Archive | `bi-archive` | |
| Clone | `bi-copy` | |

**Removed:** ~~`bi-plus-circle`~~ (use `bi-plus-lg`), ~~`bi-check-circle`~~ (use `bi-check-lg`). `python scripts/rule_checks.py icon-class` rejects `bi bi-` and these names in a `class` attribute.

Sizes: inherit from parent (default), `fs-7` for compact, `fs-4` for featured.

### House icons

Houses can carry an inline SVG badge rendered next to the house name (gang rows,
list headers, house filters). Render it with the `{% house_icon house %}` template
tag — never hand-roll the markup — which emits a sanitised, `currentColor`-filled
`<svg class="house-icon">`. The icon inherits the surrounding text colour and sits
inline with the name:

```html
{% load color_tags %}
<div>{{ list.content_house_name }}{% house_icon list.content_house_cached %}</div>
```

`.house-icon` scales the glyph ~25% larger than a Bootstrap Icon and nudges it
to sit centred on the text, both via a single `transform` (`translateY(...) scale(...)`).
The transform is deliberate: it is purely visual and never feeds the line-box
calculation, so the badge does **not** inflate the row's line-height — whereas a larger
`width`/`height` or a `vertical-align` offset both would, and noticeably so in tight
(`line-height: 1`) rows. The inline margins reserve horizontal breathing room for the
visually-larger glyph. The tag is currently gated to the **House Icons Alpha** group and
renders nothing for houses without an icon or for users outside the group.

---

## Containers & Cards

| Pattern | Classes | When to use |
|---------|---------|-------------|
| Standard container | `border rounded p-3` | Grouped content, forms, callouts |
| Compact container | `border rounded p-2` | Inline metadata, section bars |
| Section header bar | `bg-body-secondary rounded px-2 py-1` | Section labels with optional action link |
| Card | `card` with `card-header`/`card-body` | **Fighter grids and equipment categories only** |

### Section header bar

The bar contains a title and optional actions. Content below the bar is padded to align with the title.

```html
<div class="d-flex justify-content-between align-items-center mb-3 bg-body-secondary rounded px-2 py-1">
    <h2 class="h5 mb-0">Section title</h2>
    <div class="hstack gap-2 section-actions">
        <span><a href="#" class="icon-link linked fs-7"><i class="bi-pencil"></i> Resources</a></span>
        <span><a href="#" class="icon-link linked fs-7"><i class="bi-plus-lg"></i> Add Gang</a></span>
    </div>
</div>
<div class="px-2">
    <!-- Section content, padded to align with title -->
</div>
```

**Actions:**

- Wrap the row in `hstack gap-2 section-actions`. `.section-actions` puts a `·` between items, so they read as one menu rather than a line of separate buttons.
- Wrap each item in its own `<span>` — the separator is a pseudo-element on the wrapper, which keeps the dots right when items are conditionally rendered.
- A link to a management page is the **icon plus the noun** — `<i class="bi-pencil"></i> Attributes`, not "Manage Attributes →". Adding uses `bi-plus-lg` ("Add Gangs"); "View all →" keeps its arrow.
- Actions are `fs-7`, and `icon-link linked` when they carry an icon.

Cards are NOT for: info panels, form wrappers, action confirmations, campaign details. Use `border rounded p-3` instead.

---

## Feedback (Alerts)

Use `alert alert-icon` everywhere. `python scripts/rule_checks.py alert-icon` rejects a colour `alert-*` that omits `alert-icon` where the Gyrinx Bootstrap sheet is loaded (`n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`). `.alert-icon` is the flex layout that pins the icon. N26 uses `c-ui.alert` and is not scanned. A page that extends `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` loads Bootstrap from a CDN, which has no `.alert-icon`. `gyrinx/templates/platform/includes/site_banner.html` keeps its own `hstack` row. Add/remove `alert-dismissible` based on context. Content uses body font size (no `alert-heading` size inflation).

```html
<div class="alert alert-danger alert-icon" role="alert">
    <i class="bi-exclamation-triangle"></i>
    <div>Error message here.</div>
</div>
```

| Colour | Icon | When |
|--------|------|------|
| `alert-success` | `bi-check-lg` | Action completed (flash messages) |
| `alert-danger` | `bi-exclamation-triangle` | Errors, validation failures |
| `alert-warning` | `bi-exclamation-triangle` | Destructive confirmations, cautions |
| `alert-info` | `bi-info-circle` | Contextual hints, "will be logged" notes |
| `alert-secondary` | `bi-info-circle` | Neutral meta info (XP display) |

For multi-line alerts with a title:

```html
<div class="alert alert-warning alert-icon" role="alert">
    <i class="bi-exclamation-triangle"></i>
    <div>
        <strong>Remove gang?</strong>
        <p class="mb-0">The gang will be archived.</p>
    </div>
</div>
```

Use `<strong>` for the title line, not `<h5 class="alert-heading">` — keeps the font size consistent within the alert.

Flash messages (after redirect) are dismissible. Inline contextual alerts are not.

---

## Buttons

| Context | Classes | Examples |
|---------|---------|---------|
| Page header action | `btn btn-primary btn-sm` | Edit (in btn-group with dropdown) |
| Form submit | `btn btn-success` | Save, Create, Confirm |
| Lifecycle action | `btn btn-success btn-sm` or `btn btn-danger btn-sm` | Start Campaign, End Campaign |
| Secondary action | `btn btn-secondary btn-sm` | Cancel, Clear |
| Destructive | `btn btn-danger btn-sm` | Delete, Archive |
| Section "add" link | `icon-link linked` in section header bar | "Add Gangs", "Add Fighter" |
| Section "manage" link | `icon-link linked` with `bi-pencil` + the noun | "Attributes", "Resources", "Assets" |
| Back link | `{% include "core/includes/back.html" %}` | All back navigation |
| Share the page | `<c-share url="…" />` — a `c-btn` link to the page; `index.js` turns the click into the share sheet or the clipboard | Gang page meta row (`variant="link"`), campaign header, help pages |

**Rules:**

- Page header: Edit + dropdown grouped in `btn-group`. "Add" links go in section header bars as `icon-link linked`, not in the page header.
- Section header actions sit in a `.section-actions` row, separated by `·` — see [Section header bar](#section-header-bar).
- Form submit: `btn-success` for save/create/confirm. `btn-primary` for search (navigation).
- Lifecycle: `btn-success` for start/reopen, `btn-danger` for end.

---

## Tables

Canonical: `table table-sm table-borderless mb-0`

Variants: add `table-fixed` for stat grids, `fs-7` for compact data.

---

## Nav Tabs

Standard Bootstrap `nav nav-tabs`. Use `fs-7 px-2 py-1` on tab buttons for compact contexts (fighter card tabs).

---

## Forms

Standard layout: `form.vstack.gap-3` containing field groups. Submit button row: `div.mt-3`.

Render fields with `{% include "core/includes/form_field.html" %}` for consistent label/input/error structure.

---

## Search Pattern

The standard search bar used on the home page, lists index, campaigns index, and add-gangs pages:

```html
<div class="input-group">
    <span class="input-group-text"><i class="bi-search"></i></span>
    <input class="form-control" type="search" placeholder="Search..." name="q" value="">
    <button class="btn btn-primary" type="submit">Search</button>
</div>
```

The search icon is in an `input-group-text` prepend. The submit button is `btn-primary` (not `btn-success` — search is navigation, not creation). Optional "Clear" link appears after the group when a query is active.

---

## Page Shells

| Shell | Width classes | Gap | Use for |
|-------|-------------|-----|---------|
| Form page | `col-12 col-md-8 col-lg-6` | `gap-3` | Edit forms, settings |
| List page | `col-lg-12 px-0` | `gap-4` | Index pages, detail pages |
| Sidebar page | `row g-4` | — | Lore, notes (with TOC nav) |

**Note:** List and detail pages are unified — both use `col-lg-12 px-0 vstack gap-4`.

---

## Page Patterns

### List/detail header

The standard page header: title left, action buttons right, metadata below.

```html
<div class="d-flex flex-column flex-md-row align-items-start align-items-md-center gap-2 mb-2">
    <h1 class="mb-0">Page Title</h1>
    <nav class="nav btn-group flex-nowrap ms-md-auto">
        <a href="#" class="btn btn-primary btn-sm"><i class="bi-pencil"></i> Edit</a>
        <a href="#" class="btn btn-success btn-sm"><i class="bi-plus-lg"></i> Add</a>
    </nav>
</div>
<div class="d-flex flex-wrap gap-2 text-secondary fs-7">
    <span><i class="bi-person"></i> Owner</span>
    <span><i class="bi-eye"></i> Public</span>
</div>
```

### User link

A username is a link to the user's page with the badge they hold after it,
drawn by `c-user-link` (`gyrinx/templates/cotton/user_link.html`):

```html
<c-user-link :user="list.owner" />
<c-user-link :user="campaign.owner" class="linked-body" />
<span class="text-secondary fs-7"><i class="bi-person" aria-hidden="true"></i> <c-user-link :user="list.owner" class="linked-secondary" /></span>
```

- Pass the user with the colon. `user="{{ list.owner }}"` stringifies it, the
  link then has no username to build from, and `python scripts/rule_checks.py cotton` fails
  the call site.
- `class` is the link style: `linked` (default), `linked-body` for names in
  body text, `linked-secondary` in metadata rows.
- The badge is dropped when the ambient `print` context flag is set, as
  `c-breadcrumb.user` does.
- A view drawing many names must
  `select_related("…__profile").prefetch_related("…__badge_grants")` on the
  queryset that carries them, or each name costs two queries. The campaign
  screens' query-count tests (`n23/core/tests/test_campaign_user_badges.py`)
  are the pattern.
- Never place it inside another link (a row wrapped in an `<a>`); link the
  row's name instead.
- An icon beside the name (the person icon in metadata rows) is decoration:
  give it `aria-hidden="true"`.

### Campaign info columns

Key metadata displayed as a horizontal flex row of label/value pairs, with a bottom border:

```html
<div class="d-flex flex-wrap gap-3 border-bottom pb-3 mb-2">
    <div class="flex-grow-1 col-md-3 flex-md-grow-0">
        <div class="caps-label">Status</div>
        <div>In Progress</div>
    </div>
    <div class="flex-grow-1 col-md-3 flex-md-grow-0">
        <div class="caps-label">Budget</div>
        <div>1500¢</div>
    </div>
    <div class="flex-grow-1 col-md-3 flex-md-grow-0">
        <div class="caps-label">Content Packs</div>
        <div>Scavvy</div>
        <a href="#" class="fs-7 linked">Edit</a>
    </div>
</div>
```

Each column: `flex-grow-1 col-md-3 flex-md-grow-0`. Label: `.caps-label`. Value: default body text. Optional action link below.

---

## Empty States

```html
<p class="text-secondary mb-0">No fighters yet.</p>
```

For inline empty values in table cells: `<span class="text-secondary fst-italic">None</span>`

---

## Comma-Separated Lists (spaceless)

When rendering a list of items inline without unwanted whitespace (e.g., rules, skills, injuries on fighter cards), use `{% spaceless %}` with `<span>` wrappers and a comma separator:

```html
{% spaceless %}
    {% for item in items %}
        <span>{{ item }}</span>
        {% if not forloop.last %}<span>,&nbsp;</span>{% endif %}
    {% endfor %}
{% endspaceless %}
```

**Why this pattern exists:** Django templates insert whitespace between tags. Without `{% spaceless %}` and `<span>` wrappers, you get `item1 , item2` instead of `item1,&nbsp;item2`. The `&nbsp;` after the comma prevents line breaks mid-list.

**Rules:**

- Wrap each item in `<span>` so `{% spaceless %}` can collapse the surrounding whitespace
- Wrap the comma+space in `<span>,&nbsp;</span>` — not a bare comma
- Use `{% if not forloop.last %}` to skip the trailing separator
- The entire block must be inside `{% spaceless %}...{% endspaceless %}`
- An optional "Edit" link can follow *outside* the `{% spaceless %}` block

---

## Confirmation Pages

Pattern: back link, `alert-warning alert-icon` explaining consequences, form with confirm button (`btn-danger`) and cancel link.

---

## Inline Action Menus

Contextual action links shown below equipment, weapons, and gear on fighter cards. The `bi-arrow-90deg-up` icon visually connects the menu to the item above. Links are separated by the `{% dot %}` tag (`&nbsp;·&nbsp;`). Requires `{% load custom_tags %}` in the template.

### Weapon menu (table row)

Inside weapon stat tables, the menu occupies a full-width `<td>` with `colspan` matching the table's column count (e.g., `colspan="9"` for the standard weapon table):

```html
{% load custom_tags %}
<tr>
    <td colspan="9" class="text-end">
        <div class="d-flex flex-wrap">
            <i class="bi-arrow-90deg-up text-secondary me-1"></i>
            <a href="..." class="link-secondary">Edit</a>
            {% dot %}
            <a href="..." class="link-secondary">Accessories</a>
            {% dot %}
            <a href="..." class="link-secondary">Cost</a>
            {% dot %}
            <a href="..." class="link-secondary">Reassign</a>
            {% dot %}
            <a href="..." class="link-danger">Delete</a>
        </div>
    </td>
</tr>
```

### Gear / default equipment menu (inline)

A `<br>` before the icon in real templates, or a `<div>` wrapper:

```html
{% load custom_tags %}
<br>
<i class="bi-arrow-90deg-up text-secondary me-1"></i>
<a href="..." class="link-secondary">Cost</a>
{% dot %}
<a href="..." class="link-secondary">Reassign</a>
{% dot %}
<a href="..." class="link-danger">Delete</a>
```

### Rules

| Element | Classes / pattern |
|---------|------------------|
| Arrow icon | `bi-arrow-90deg-up text-secondary me-1` |
| Action link | `link-secondary` (edit, cost, reassign, accessories) |
| Destructive link | `link-danger` (delete, archive) |
| Sell link | `link-warning` (stash sell actions) |
| Separator | `{% dot %}` renders `&nbsp;·&nbsp;` (requires `{% load custom_tags %}`) |
| Wrapper (table) | `d-flex flex-wrap` inside full-width `<td>` |
| Wrapper (inline) | `<br>` before icon (in real templates), or a `<div>` wrapper |

---

## Custom CSS Classes

| Class | Purpose |
|-------|---------|
| `.alert-icon` | Flex layout for alerts with pinned icon |
| `.caps-label` | Uppercase, tracked, semibold section labels |
| `.section-actions` | Section header action row; puts `·` between wrapped items |
| `.linked` | Composed link style (secondary, underline-opacity) |
| `.fs-7` | Compact font size (0.79rem) |
| `.mb-last-0` | Remove margin from last child in rich text |
| `.flash-warn` | 2s warning-colour fade animation for new items |
| `.tooltipped` | Info-underline style with help cursor |
| `.table-fixed` | `table-layout: fixed` for stat grids |
| `.house-icon` | Inline house SVG badge; `transform`-scaled ~25% (line-height safe), `currentColor`; emitted by `{% house_icon house %}` |
