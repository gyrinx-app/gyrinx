# N26 design scorecard

Use the [inventory](n26-design-audit.md) to choose a pattern and a real
consumer. Follow the [design checks](testing.md#n26-design-checks) before and
after a shared change. Record the revision, platform, theme and viewport.
A wider scan can change totals without introducing a defect.

## Catalogue and source checks

The reference is `1f9969fe5`. The source counts below use `355da1b35`.
A rendered demo has matching source and a unique anchor. The intentionally
empty post-cycle summary has its own assertion. Interaction coverage is
separate.

| Measure | Reference | Current | Goal |
| --- | ---: | ---: | --- |
| Entries with a rendered demo and matching source | 136/136 | 137/137 | All |
| Entries with implementation metadata | 136/136 | 137/137 | All |
| Cotton templates with source documentation | 121/136 | 121/136 | Explain the 15 kit defaults |
| Catalogue examples | 368 | 373 | Cover distinct states |
| React design findings | 152 | 104 | Reduce inherited debt, block new findings |
| Copies of the exact field-only fallback in islands | 7 | 0 | Keep the shared default in `FieldErrorSummary` |

Start with the [React directory](https://gyrinx.app/n26/design/react/ui/).
117 of its 145 exports link to a catalogue entry. The other 28 have
source and props there. The [gallery](https://gyrinx.app/n26/design/gallery/)
has 58 runnable React examples across 26 entries. Of these, 55 have
[a Cotton comparison](https://gyrinx.app/n26/design/gallery/?compare=1)
in 24 entries. Live search and both Filter form examples stand alone.

| Level | Entries | Demos | Entries with a React example | React examples | Pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Foundations](https://gyrinx.app/n26/design/gallery/?level=foundations) | 3 | 7 | 2 | 3 | 3 |
| [Primitives](https://gyrinx.app/n26/design/gallery/?level=primitives) | 18 | 50 | 8 | 24 | 24 |
| [Layout](https://gyrinx.app/n26/design/gallery/?level=layout) | 6 | 11 | 2 | 4 | 4 |
| [Components](https://gyrinx.app/n26/design/gallery/?level=components) | 60 | 154 | 6 | 9 | 8 |
| [Compositions](https://gyrinx.app/n26/design/gallery/?level=compositions) | 31 | 99 | 6 | 12 | 10 |
| [Patterns](https://gyrinx.app/n26/design/gallery/?level=patterns) | 11 | 35 | 1 | 3 | 3 |
| [Pages](https://gyrinx.app/n26/design/gallery/?level=pages) | 8 | 17 | 1 | 3 | 3 |
| **Total** | **137** | **373** | **26** | **58** | **55** |

83 entries have a direct React connection. The table below counts each
connection. One entry can have several. An adapter implements the same
concept in React. A mount runs an interaction inside Cotton. An alternative
offers a different contract, such as a single date instead of a range.
Unmapped entries may still contain React controls.

| Level | React only | Adapter | Mount | Alternative | Unmapped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Foundations | 0 | 3 | 0 | 0 | 0 |
| Primitives | 0 | 13 | 1 | 2 | 4 |
| Layout | 0 | 2 | 0 | 0 | 4 |
| Components | 0 | 28 | 9 | 5 | 25 |
| Compositions | 1 | 16 | 6 | 2 | 10 |
| Patterns | 0 | 2 | 4 | 3 | 5 |
| Pages | 0 | 1 | 1 | 1 | 6 |
| **Total** | **1** | **65** | **21** | **13** | **54** |

[Filter form](https://gyrinx.app/n26/design/c/filter-form/) is the first
React-only entry. Both exports have source documentation. The other 136
entries have resolved Cotton templates and props, 103 local and 33 from
the kit. To recount, group `BY_SLUG.values()` by `family.level` in
`n26/designsystem/catalog.py`. Use `react_demos` for runnable examples and
`paired_demos` for comparisons. `TestTheReactMarks` in
`n26/designsystem/tests.py` checks exports and island entry points.

## Browser evidence

Run the [full browser matrix](testing.md#n26-design-checks) using Chromium on
macOS with fixed player data. The comparison uses widths of 375, 768 and
1440px in both themes. The latest complete run at `c87a0d601` produced
2,494 screenshots. It covered all 373 demos at each width and theme,
19 gallery views, staff tools and seven player states. For comparison
with the reference, count the original five player states separately.

| Measure | Reference | Latest full run |
| --- | ---: | ---: |
| Entries captured at all three widths in both themes | 136/136 | 137/137 |
| Detail pages wider than the viewport at each width | 13 / 1 / 0 | 0 / 0 / 0 |
| Demo canvases with overflow at each width | 16 / 1 / 0 | 0 / 0 / 0 |
| Entries with axe findings in light / dark | 55 / 53 | 43 / 37 |
| Player axe findings across five states and six settings | 54 | 6 |

No measured page or demo canvas exceeded its available width. This
does not catch a menu painted over a name, a toast obscuring a focused
button or controls inside a scrolling table. Inspect the actual controls
at 320px and with long names as well.

Each affected entry counts once per theme. The five player states are the
gang sheet, Hire, campaign, and initial and rejected credit forms. Their
remaining reports are the light Lore and Notes tabs. The dashboard and
Gangs had no findings at any width. Linux has a separate allowance for a
campaign gang link near its owner link. Treat these as review candidates.
Player page overflow and new findings outside the recorded allowances fail
the check.

Compared with `272a7bda3`, 2,434 captures matched exactly, 48 changed at
the same size and 12 changed size. None were added or removed. Of the 60
differences, 30 were [active tab labels](https://github.com/gyrinx-app/gyrinx/pull/3898),
six were the [gang sheet](https://github.com/gyrinx-app/gyrinx/pull/3893),
six were the React directory and 12 showed the destination prompt in
[equipment dialogs](https://github.com/gyrinx-app/gyrinx/pull/3896).
Three changes of 2 to 12 pixels on Gangs, Rich text and Switch had no
visible layout effect.

The three remaining differences exposed a problem. A pinned tooltip can
move while the example loads and extend below its capture. Check the
tooltip against its trigger and the canvas on first load. Keep the
original captures for comparison. The local rerun allowed 45 seconds for
navigation on a busy host. The assertions and CI limits stayed the same.

## Repeated decisions

Compare the same source set at `3a27bcecd` and `355da1b35`. Count direct
JSX uses in non-test TSX under `n26/frontend/islands` and `ui`, excluding
gallery and demo islands. These are places to inspect. Dynamic labels,
conditional branches and different permissions can change what appears.

| Arrangement | Earlier | Current |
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
| Typography | 89 | 57 |
| Feedback | 28 | 18 |
| Hook dependencies | 14 | 13 |
| Controls | 10 | 7 |
| Layout | 7 | 5 |
| Headings | 4 | 4 |
| Literal colour | 0 | 0 |

The scan grew from 316 to 442 files. Findings span 43 files, down from 54.
The scan flagged 236 dynamic expressions for review. These totals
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
