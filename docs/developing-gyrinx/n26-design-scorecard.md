# N26 design scorecard

Use the [inventory](n26-design-audit.md) to choose a pattern and a real
consumer. Follow the [design checks](testing.md#n26-design-checks) before and
after a shared change. Record the revision, platform, theme and viewport.
A wider scan can change totals without introducing a defect.

## Catalogue and source checks

The reference is `1f9969fe5`. The source counts and browser captures use
the same combined build described below.
A rendered demo has matching source and a unique anchor. The intentionally
empty post-cycle summary has its own assertion. Interaction coverage is
separate.

| Measure | Reference | Current | Goal |
| --- | ---: | ---: | --- |
| Entries with a rendered demo and matching source | 136/136 | 140/140 | All |
| Entries with implementation metadata | 136/136 | 140/140 | All |
| Cotton templates with source documentation | 121/136 | 122/137 | Explain the 15 kit defaults |
| Catalogue examples | 368 | 378 | Cover distinct states |
| React design findings | 152 | 92 | Reduce inherited debt, block new findings |
| Copies of the exact field-only fallback in islands | 7 | 0 | Keep the shared default in `FieldErrorSummary` |

Start with the [React directory](https://gyrinx.app/n26/design/react/ui/).
124 of its 149 exports link to a catalogue entry. The other 25 have
source and props there. The [gallery](https://gyrinx.app/n26/design/gallery/)
has 65 runnable React examples across 31 entries. Of these, 59 have
[a Cotton comparison](https://gyrinx.app/n26/design/gallery/?compare=1)
in 27 entries. Live search, Bulk selection, Counter adjustment and Filter
form account for the six examples without a Cotton counterpart.

| Level | Entries | Demos | Entries with a React example | React examples | Pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Foundations](https://gyrinx.app/n26/design/gallery/?level=foundations) | 3 | 7 | 2 | 3 | 3 |
| [Primitives](https://gyrinx.app/n26/design/gallery/?level=primitives) | 18 | 50 | 8 | 24 | 24 |
| [Layout](https://gyrinx.app/n26/design/gallery/?level=layout) | 6 | 11 | 2 | 4 | 4 |
| [Components](https://gyrinx.app/n26/design/gallery/?level=components) | 61 | 156 | 8 | 11 | 10 |
| [Compositions](https://gyrinx.app/n26/design/gallery/?level=compositions) | 33 | 102 | 8 | 15 | 10 |
| [Patterns](https://gyrinx.app/n26/design/gallery/?level=patterns) | 11 | 35 | 2 | 5 | 5 |
| [Pages](https://gyrinx.app/n26/design/gallery/?level=pages) | 8 | 17 | 1 | 3 | 3 |
| **Total** | **140** | **378** | **31** | **65** | **59** |

86 entries have a direct React connection. The table below counts each
connection. One entry can have several. An adapter implements the same
concept in React. A mount runs an interaction inside Cotton. An alternative
offers a different contract, such as a single date instead of a range.
Unmapped entries may still contain React controls.

| Level | React only | Adapter | Mount | Alternative | Unmapped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Foundations | 0 | 3 | 0 | 0 | 0 |
| Primitives | 0 | 13 | 1 | 2 | 4 |
| Layout | 0 | 2 | 0 | 0 | 4 |
| Components | 0 | 30 | 10 | 5 | 25 |
| Compositions | 3 | 16 | 6 | 2 | 10 |
| Patterns | 0 | 2 | 4 | 3 | 5 |
| Pages | 0 | 1 | 1 | 1 | 6 |
| **Total** | **3** | **67** | **22** | **13** | **54** |

[Bulk selection](https://gyrinx.app/n26/design/c/bulk-selection/),
[Counter adjustment](https://gyrinx.app/n26/design/c/counter-adjustment/)
and [Filter form](https://gyrinx.app/n26/design/c/filter-form/) run in React
only. The other 137 entries have Cotton templates and props, 104 local and 33 from
the kit. To recount, group `BY_SLUG.values()` by `family.level` in
`n26/designsystem/catalog.py`. Use `react_demos` for runnable examples and
`paired_demos` for comparisons. `TestTheReactMarks` in
`n26/designsystem/tests.py` checks exports and island entry points.

## Browser evidence

Run the [full browser matrix](testing.md#n26-design-checks) using Chromium on
macOS with fixed player data. The comparison uses widths of 375, 768 and
1440px in both themes. On 20 December 2026 the combined
build used the roster and campaign at `419381d8b`, the catalogue and
payment changes through `9bb322a1c`, search at `d38abd2e7` and Hire at
`d44b92a2d`. Chromium 160 captured 2,524 images, including 378 examples
per setting, 19 gallery views per setting, staff tools and seven player
states. The reference included five of those player states.

| Measure | Reference | Combined build |
| --- | ---: | ---: |
| Entries captured at all three widths in both themes | 136/136 | 140/140 |
| Detail pages wider than the viewport at each width | 13 / 1 / 0 | 0 / 0 / 0 |
| Demo canvases with overflow at each width | 16 / 1 / 0 | 0 / 0 / 0 |
| Entries with axe findings in light / dark | 55 / 53 | 40 / 37 |
| Player axe findings across five states and six settings | 54 | 0 |

Count each affected entry once per theme. The five player states are the
gang sheet, Hire, campaign and the initial and rejected credit forms.
Dashboard and Gangs also had no reported violations on macOS. Linux has
a separate allowance for a campaign gang link near its owner link.
Review incomplete checks manually, especially contrast on variable
backgrounds. A clean page width can still hide the last columns of a
wide weapons table. Try scrolling it with the keyboard.

Against `6fa3dd46a`, 2,262 images matched exactly, 200 changed at the same
size and 56 changed size. Section navigation added six images. None were
removed. The differences include the search field across lists, the
order of content on the gang sheet and campaign, and the updated gallery
and React directory. Both credit states matched at all six settings.

## What players can reach

These positions come from populated fixtures in the linked reviews.
Repeat with comparable data before attributing a difference to layout.

| Task | Before | After | Check on return |
| --- | ---: | ---: | --- |
| [First fighter](https://github.com/gyrinx-app/gyrinx/pull/3972) at 375px | 1,102px down | 341px | Compare paired stat rows after a long name wraps |
| [First campaign gang](https://github.com/gyrinx-app/gyrinx/pull/3973) at 375px | 1,353px down | 644px | Reopen details and follow a section link |
| [First battle](https://github.com/gyrinx-app/gyrinx/pull/3973) at 1440px | 1,183px down | 415px | Go back from a battle and check the active section |
| [Hire payment](https://github.com/gyrinx-app/gyrinx/pull/3976) at 375px with doubled text | Last digit visible | All five digits visible | Correct a rejected price without losing the selection |

## Repeated decisions

Compare the same source set at `3a27bcecd` and `355da1b35`. Count direct
JSX uses in non-test TSX under `n26/frontend/islands` and `ui`, excluding
gallery and demo islands. These are places to inspect. Dynamic labels,
conditional branches and different permissions can change what appears.

| Arrangement | 3a27bcecd | 355da1b35 |
| --- | ---: | ---: |
| Direct `FormActions` uses | 51 in 44 files | 50 in 42 files |
| Direct `CommandActions` uses | 11 | 18 |
| Literal number fields using `Input` | 49 of 52 | 44 of 47 |
| Raw number fields in price editors | 3 | 3 |

Use the [arrangements by task](n26-design-audit.md#reuse-the-same-arrangement-for-the-same-task)
to find a comparable page. Check the line price in Hire, Equip and
`ui/Equipment.tsx` before changing shared number entry. A given footer
can serve several paths, including recovery after a lost response.

## Retiring debt

| React rule | Reference | Current |
| --- | ---: | ---: |
| Typography | 89 | 53 |
| Feedback | 28 | 15 |
| Hook dependencies | 14 | 12 |
| Controls | 10 | 7 |
| Layout | 7 | 3 |
| Headings | 4 | 2 |
| Literal colour | 0 | 0 |

The scan grew from 316 to 472 files. Findings span 38 files, down from 54.
The scan flagged 210 dynamic expressions for review. These totals
include changes elsewhere on main.

- **Block regressions.** Run `npm run lint:n26-design` and
  `npm run test:n26-design`. The ratchet rejects a new fingerprint even if
  another disappears. Run the Django catalogue checks for broken examples.
  Player captures reject new axe violations. Remove allowances with fixes.
- **Inspect candidates.** Use `npm run --silent lint:n26-design -- --report`
  for source locations. Check focus and recovery before sharing a form
  footer. The crew editor still needs its selection-specific guidance.
- **Judge the result.** Inspect adjacent controls, hierarchy, grouping,
  clipped focus, intended scrolling and incomplete axe checks. Confirm the
  change on a real screen as well as in the example. Review unexpected
  differences individually before accepting a new reference.
