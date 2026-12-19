# N26 design scorecard

Use the [catalogue](/n26/design/) to choose a pattern. Use the
[design checks](testing.md#n26-design-checks) to compare changes. Update the
current column when a change affects these counts. State which revision and
coverage were measured so a wider scan can be distinguished from a regression.

## Starting measurements

The reference is `1f9969fe5`. The browser suite ran against the same application
with fixed player data and Chromium on macOS at 375, 768 and 1440px in both themes.
The [catalogue check](https://github.com/gyrinx-app/gyrinx/pull/3745) expanded
Django render coverage from a sample of 23 entries to every registered entry.

| Measure | Starting value | Current | Goal |
| --- | ---: | ---: | --- |
| Entries with a rendered demo and matching source | 136/136 | 136/136 | All |
| Entries with a resolved Cotton source and props block | 136/136 | 136/136 | All |
| Entries with a source documentation comment | 121/136 | 121/136 | Explain the remaining 15 kit defaults |
| Entries exercised in both themes at all three widths | 136/136 | 136/136 | All |
| Catalogue examples | 368 | 369 | Demonstrate distinct states |
| React design findings | 152 | 135 | Reduce, no new findings |
| Repeated field error summaries in islands | 7 | 7 | Consolidate equivalent behaviour |
| Detail pages with horizontal overflow at 375 / 768 / 1440px | 13 / 1 / 0 | 13 / 1 / 0 | None |
| Demo canvases with overflow at those widths | 16 / 1 / 0 | 16 / 1 / 0 | Review long content and intended scrolling |
| Axe violations on player screens, counting each state and viewport | 54 | 6 | Reduce, no new violations |
| Entries with axe findings in light / dark demos | 55 / 53 | 46 / 39 | Review each affected example |
| Unexplained changes in repeated full captures | 0/2,310 | 0/2,310 | None |

A working demo here means that the example renders, the code matches and the
browser can capture it. The deliberately absent empty post-cycle summary has
its own assertion. Only the interactions exercised by tests have been checked.
The original 368 examples covered selected states and prop combinations.
The new [empty table](/n26/design/c/sortable-table/#demo-empty) demonstrates
when sorting and grouping first appear. Two full runs in [the browser checks PR](https://github.com/gyrinx-app/gyrinx/pull/3747)
matched exactly. The next comparison found two changes. The first mobile
breadcrumb gained the staff badge when the fixture began supplying a profile.
Seven pixels on the editor's redo icon varied with antialiasing. Both were
reviewed without changing the pixel comparison.

The button run on top of `73f8647f5` matched 2,103 of 2,310 captures exactly.
The other 207 show updated success and danger colours or a pending control
holding its resting colour. Dark Save text contrast rose from 3.21 to 6.74
at rest, 8.40 on hover and 10.67 on press. All six dark Save reports cleared
and the browser suite now rejects their return. The React count already
stood at 151 before the button change.

The 136 source records include 103 local templates and 33 from the installed
kit. The sidebar marks 23 entries for React, combining 20 with mounted
interactions and three documented radio adapters. This is a count of existing
annotations. Equivalent React components and React-only exports still need a
separate inventory.

## Reading the results

- **Block regressions.** The React ratchet checks each fingerprint against its
  allowance. The browser suite checks page overflow and new axe findings on
  the gang, credits, campaign and Hire screens, including rejected credits.
  Across three widths and two themes, the gang figures change removed 18
  name mismatches and 24 small targets in Hire. After the Save and Hire
  fixes, the same five player states on macOS have six findings left, all
  on the light Lore and Notes tabs. The React count includes unrelated
  reductions on main. The figures change adds no design findings.
  The Linux runner also reports a small campaign gang link at mobile and
  desktop widths. The checks no longer allow 5px of gang page overflow when
  the scrollbar leaves 360px. Remove each allowance with its fix.
- **Inspect candidates.** Review computed styles, clipping, intentional scroll
  containers, axe incomplete checks and repeated reports of the same control.
  For the gallery, count each component slug once per theme if any demo has
  a violation at any width. Keep deliberate counterexamples separate from
  confirmed defects. The rich text source sample alone widens a 375px page
  by 2,768px.
- **Use judgement.** Review image differences at actual size, especially layout,
  hierarchy, focus and long labels. Explain each intended change and check its
  consumers. A matching screenshot cannot establish usability or accessibility.

The initial 152 findings across 54 files comprise 89 typography, 28 feedback,
14 Hook dependency, 10 control, seven layout and four heading findings.
The literal colour check starts at zero. The scanner also identifies 225
dynamic expressions for review across 316 files. Run
`npm run --silent lint:n26-design -- --report` for the breakdown.

Track one repeated application pattern separately. Hire, Manage credits, Edit
holding, Edit asset type, Campaign table, Campaign tables and New table each
render the same fallback when only field errors are present. Find the copies
with `rg -F '<p>Check the highlighted fields.</p>' n26/frontend/islands`.
Verify focus, server errors and conflict recovery before consolidating them.
