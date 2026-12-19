# N26 design scorecard

Use the [inventory](n26-design-audit.md) to choose a pattern and a real
consumer. Follow the [design checks](testing.md#n26-design-checks) before and
after a shared change. Record the revision, platform, theme and viewport.
A wider scan can change totals without introducing a defect.

## Catalogue and source checks

The reference is `1f9969fe5`. The current source and Django render checks
use `39d06b788`. A rendered demo has matching source and a unique anchor.
The intentionally empty post-cycle summary has its own assertion.
Interaction coverage is separate.

| Measure | Reference | Current | Goal |
| --- | ---: | ---: | --- |
| Entries with a rendered demo and matching source | 136/136 | 136/136 | All |
| Entries with a resolved Cotton template and props | 136/136 | 136/136 | All |
| Entries with a source documentation comment | 121/136 | 121/136 | Explain the 15 kit defaults |
| Catalogue examples | 368 | 369 | Cover distinct states |
| React design findings | 152 | 135 | Reduce inherited debt, block new findings |
| Copies of the field-only error message in islands | 7 | 7 | Share equivalent behaviour |

The [gallery](https://gyrinx.app/n26/design/gallery/) derives its levels and
families from `n26/designsystem/catalog.py`. All 136 entries have Cotton
templates, 103 local and 33 from the kit. Mounts, adapters and alternatives
overlap. **Unmapped** means no direct mount, adapter or alternative is
recorded for that entry. A nested control can still use React.

| Level | Entries | Demos | Unmapped | Adapter | Mount | Alternative | Paired entries | Pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Foundations](https://gyrinx.app/n26/design/gallery/?level=foundations) | 3 | 7 | 0 | 3 | 0 | 0 | 0 | 0 |
| [Primitives](https://gyrinx.app/n26/design/gallery/?level=primitives) | 18 | 50 | 4 | 13 | 1 | 1 | 8 | 14 |
| [Layout](https://gyrinx.app/n26/design/gallery/?level=layout) | 6 | 11 | 4 | 2 | 0 | 0 | 0 | 0 |
| [Components](https://gyrinx.app/n26/design/gallery/?level=components) | 60 | 152 | 25 | 28 | 9 | 5 | 1 | 1 |
| [Compositions](https://gyrinx.app/n26/design/gallery/?level=compositions) | 30 | 97 | 13 | 13 | 6 | 2 | 0 | 0 |
| [Patterns](https://gyrinx.app/n26/design/gallery/?level=patterns) | 11 | 35 | 5 | 2 | 4 | 3 | 0 | 0 |
| [Pages](https://gyrinx.app/n26/design/gallery/?level=pages) | 8 | 17 | 7 | 1 | 0 | 1 | 0 | 0 |
| **Total** | **136** | **369** | **58** | **62** | **20** | **12** | **9** | **15** |

The sidebar now marks 78 entries with React support, up from 23. The
[React directory](https://gyrinx.app/n26/design/react/ui/) lists 133 public UI
exports. Of these, 111 link to catalogue entries and 22 stand alone. A
mount runs inside Cotton. An adapter implements the corresponding UI in
React. An alternative has a different contract. For example, `DateInput`
supports one date while the Cotton picker can select a range.

Count [live pairs](https://gyrinx.app/n26/design/gallery/?compare=1) only
when a matching React example exists for the same demo. A mount alone
does not qualify. `TestTheReactMarks` in `n26/designsystem/tests.py`
checks the generated declarations and island entry points. Recount by
level using each entry’s `demos`, `react_adapters`, `react_mounts`,
`react_alternatives` and `react_demos`.

## Browser evidence

Run the [full browser matrix](testing.md#n26-design-checks) using Chromium on
macOS with fixed player data. The comparison uses widths of 375, 768 and
1440px in both themes. The latest complete run at `39d06b788` produced
2,412 screenshots. It covered 369 demos at each width and theme, 12 gallery
views, the staff tools and seven player states. The dashboard and gang
index are new, so compare the five original player states separately.

| Measure | Reference | Latest full run |
| --- | ---: | ---: |
| Entries captured at all three widths in both themes | 136/136 | 136/136 |
| Detail pages wider than the viewport at each width | 13 / 1 / 0 | 6 / 1 / 0 |
| Demo canvases with overflow at each width | 16 / 1 / 0 | 9 / 1 / 0 |
| Entries with axe findings in light / dark | 55 / 53 | 45 / 38 |
| Player axe findings across five states and six settings | 54 | 6 |

At 375px, inspect rich text, radio cards, navigation, pagination, action
bars and model cards. Only the rich text sanitising example still widens
the page at 768px. The gang sheet budget example has internal overflow at
375px. Distinguish an intentionally scrollable region from a hidden action.
No measured gallery or player page exceeded its viewport.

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

## Retiring debt

| React rule | Reference | Current |
| --- | ---: | ---: |
| Typography | 89 | 76 |
| Feedback | 28 | 26 |
| Hook dependencies | 14 | 14 |
| Controls | 10 | 9 |
| Layout | 7 | 6 |
| Headings | 4 | 4 |
| Literal colour | 0 | 0 |

The scan grew from 316 to 339 files. Findings span 52 files, down from 54.
Dynamic expressions for review changed from 225 to 224. These totals
include changes elsewhere on main.

- **Block regressions.** Run `npm run lint:n26-design` and
  `npm run test:n26-design`. The ratchet rejects a new fingerprint even if
  another disappears. Run the Django catalogue checks for broken examples.
  Player captures reject new axe violations. Remove allowances with fixes.
- **Inspect candidates.** Use `npm run --silent lint:n26-design -- --report`
  for source locations. Find the seven field-only messages with
  `rg -F '<p>Check the highlighted fields.</p>' n26/frontend/islands`.
  Check focus and recovery in Hire, Manage credits, Edit holding, Edit asset
  type, Campaign table, Campaign tables and New table before consolidating.
- **Judge the result.** Inspect adjacent controls, hierarchy, grouping,
  clipped focus, intended scrolling and incomplete axe checks. Confirm the
  change on a real screen as well as in the example. Review unexpected
  differences individually before accepting a new reference.
