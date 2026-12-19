# N26 design scorecard

Use the [inventory](n26-design-audit.md) to choose a pattern and a real
consumer. Follow the [design checks](testing.md#n26-design-checks) before and
after a shared change. Record the revision, platform, theme and viewport.
A wider scan can change totals without introducing a defect.

## Catalogue and source checks

The reference is `1f9969fe5`. The current source and Django render checks
use `3a27bcecd`. A rendered demo has matching source and a unique anchor.
The intentionally empty post-cycle summary has its own assertion.
Interaction coverage is separate.

| Measure | Reference | Current | Goal |
| --- | ---: | ---: | --- |
| Entries with a rendered demo and matching source | 136/136 | 136/136 | All |
| Entries with a resolved Cotton template and props | 136/136 | 136/136 | All |
| Entries with a source documentation comment | 121/136 | 121/136 | Explain the 15 kit defaults |
| Catalogue examples | 368 | 371 | Cover distinct states |
| React design findings | 152 | 117 | Reduce inherited debt, block new findings |
| Copies of the exact field-only fallback in islands | 7 | 0 | Keep the shared default in `FieldErrorSummary` |

The [gallery](https://gyrinx.app/n26/design/gallery/) derives its levels and
families from `n26/designsystem/catalog.py`. All 136 entries have Cotton
templates, 103 local and 33 from the kit. Mounts, adapters and alternatives
overlap. **Unmapped** means no direct mount, adapter or alternative is
recorded for that entry. A nested control can still use React.

| Level | Entries | Demos | Unmapped | Adapter | Mount | Alternative | Paired entries | Pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Foundations](https://gyrinx.app/n26/design/gallery/?level=foundations) | 3 | 7 | 0 | 3 | 0 | 0 | 2 | 3 |
| [Primitives](https://gyrinx.app/n26/design/gallery/?level=primitives) | 18 | 50 | 4 | 13 | 1 | 2 | 8 | 24 |
| [Layout](https://gyrinx.app/n26/design/gallery/?level=layout) | 6 | 11 | 4 | 2 | 0 | 0 | 1 | 3 |
| [Components](https://gyrinx.app/n26/design/gallery/?level=components) | 60 | 154 | 25 | 28 | 9 | 5 | 5 | 8 |
| [Compositions](https://gyrinx.app/n26/design/gallery/?level=compositions) | 30 | 97 | 13 | 13 | 6 | 2 | 1 | 5 |
| [Patterns](https://gyrinx.app/n26/design/gallery/?level=patterns) | 11 | 35 | 5 | 2 | 4 | 3 | 0 | 0 |
| [Pages](https://gyrinx.app/n26/design/gallery/?level=pages) | 8 | 17 | 6 | 1 | 1 | 1 | 0 | 0 |
| **Total** | **136** | **371** | **57** | **62** | **21** | **13** | **17** | **43** |

The sidebar now marks 79 entries with React support, up from 23. The
[React directory](https://gyrinx.app/n26/design/react/ui/) lists 134 public UI
exports. Of these, 112 link to catalogue entries and 22 stand alone. A
mount runs inside Cotton. An adapter implements the corresponding UI in
React. An alternative has a different contract. For example, `DateInput`
supports one date while the Cotton picker can select a range.

Count [live pairs](https://gyrinx.app/n26/design/gallery/?compare=1) only
when a matching React example exists for the same demo. A mount alone
does not qualify. One extra React-only search example brings the runnable
React total to 44 across 18 entries. `TestTheReactMarks` in `n26/designsystem/tests.py`
checks the generated declarations and island entry points. Recount by
level using each entry’s `demos`, `react_adapters`, `react_mounts`,
`react_alternatives` and `react_demos`.

## Browser evidence

Run the [full browser matrix](testing.md#n26-design-checks) using Chromium on
macOS with fixed player data. The comparison uses widths of 375, 768 and
1440px in both themes. The latest complete run at `3a27bcecd` produced
2,456 screenshots. It covered 371 demos at each width and theme, 15 gallery
views, the staff tools and seven player states. The dashboard and gang
index are new, so compare the five original player states separately.

| Measure | Reference | Latest full run |
| --- | ---: | ---: |
| Entries captured at all three widths in both themes | 136/136 | 136/136 |
| Detail pages wider than the viewport at each width | 13 / 1 / 0 | 0 / 0 / 0 |
| Demo canvases with overflow at each width | 16 / 1 / 0 | 0 / 0 / 0 |
| Entries with axe findings in light / dark | 55 / 53 | 45 / 38 |
| Player axe findings across five states and six settings | 54 | 6 |

No measured page or demo canvas exceeded its available width. This
does not catch a menu painted over a name, a toast obscuring a focused
button or controls inside a scrolling table. Inspect the actual controls
at 320px and with long names as well.

Each affected entry counts once per theme. The five player states are the
gang sheet, Hire, campaign, and initial and rejected credit forms. Their
remaining reports are the light Lore and Notes tabs. The dashboard adds
one report per light width. Linux has a separate allowance for a campaign
gang link near its owner link. These are review candidates. Player page
overflow and new findings outside the recorded allowances fail the check.

Two reference runs matched all 2,310 captures. The larger matrix has
different routes and example counts. Compare matching routes at the
same width and theme and inspect additions separately.

The button run on top of `73f8647f5` changed 207 of 2,310 captures.
Review identified updated success and danger colours and pending controls
holding their resting fill. Earlier comparisons also identified a fixture’s
staff badge and seven antialiased pixels on an editor icon. Preserve the
pixel diff and explain rendering noise.

## Repeated decisions

Use the [arrangements by task](n26-design-audit.md#reuse-the-same-arrangement-for-the-same-task)
to pick a comparable page. At `3a27bcecd` the non-test TSX files in
`n26/frontend/islands` and `ui`, excluding gallery and demo islands, had
51 direct `FormActions` uses in 44 files. Of 29 blocks with a literal
Cancel label, 20 put it first, one followed another navigation control,
seven put it last and Equip used both orders. Dynamic labels were
excluded. Check the rendered order before migrating a caller.

Of 52 literal number fields, 49 already used `Input`. The remaining
three were price editors. Compare the meaning of Enter, Reset and an
empty value before changing the appearance of the field.

## Retiring debt

| React rule | Reference | Current |
| --- | ---: | ---: |
| Typography | 89 | 66 |
| Feedback | 28 | 20 |
| Hook dependencies | 14 | 14 |
| Controls | 10 | 7 |
| Layout | 7 | 6 |
| Headings | 4 | 4 |
| Literal colour | 0 | 0 |

The scan grew from 316 to 385 files. Findings span 49 files, down from 54.
The scan flagged 225 dynamic expressions for review. These totals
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
