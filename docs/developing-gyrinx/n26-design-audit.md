# N26 design inventory

Find the closest task in the [staff catalogue](https://gyrinx.app/n26/design/)
and on a real screen. Reuse the highest-level component that fits. For
interactions, start with the [React exports](https://gyrinx.app/n26/design/react/ui/).
A Cotton example can mount React for just one control. See
[React workflows](react.md) for commands and recovery and
[form hierarchy](n26-form-hierarchy.md) for editing screens.

The [scorecard](n26-design-scorecard.md) records the latest full run.
Update the gallery when a new pattern can serve another screen. Check a
real consumer in both themes, on phone and desktop, then run the
[design checks](testing.md#n26-design-checks) before merging.
Earlier reviews used synthetic data for 38 player and authoring screens
and states at 320, 375, 768, 1024 and 1440px in both themes. They also
covered read-only gang and campaign views at 375 and 1440px. Reproduce
these observations when changing the affected screen.

## Choose the right level

| What the reader needs | Where to start | Example |
| --- | --- | --- |
| Act on a selection or finish a form | Compositions → Controls | [Action bar](https://gyrinx.app/n26/design/c/action-bar/) for related actions, [Form actions](https://gyrinx.app/n26/design/c/form-actions/) for submitting or cancelling |
| Understand a few facts together | Compositions → Summaries | [Gang figures](https://gyrinx.app/n26/design/c/gang-figures/) for balances, [Roll result](https://gyrinx.app/n26/design/c/roll-result/) for an outcome |
| Inspect or manage part of a screen | Compositions → Panels | [Model card](https://gyrinx.app/n26/design/c/model-card/) for a fighter, [Campaign assets](https://gyrinx.app/n26/design/c/campaign-assets/) for holdings |
| Complete a task across states | [Patterns](https://gyrinx.app/n26/design/gallery/?level=patterns) and [Pages](https://gyrinx.app/n26/design/gallery/?level=pages) | Compare Hire fighters with Equip, or the form page with Create gang |

## Reuse the same arrangement for the same task

Start with the object the player wants to change. Keep the action beside
that object when the layout wraps. Use these defaults in React. Change
the arrangement when permissions, scope or the time a change takes effect
make the task different.

| Player task | Reuse | Check on a real screen |
| --- | --- | --- |
| Know where I am | Keep the current gang or campaign in [site navigation](https://gyrinx.app/n26/design/c/site-nav/). Use `PageFrame`, breadcrumbs and one title. Keep links between tasks near the identity. | Campaign Log, Battles and [Phases & cycles](https://github.com/gyrinx-app/gyrinx/pull/3835) keep the campaign switcher. On [Home](https://github.com/gyrinx-app/gyrinx/pull/3898), the active label and underline identify the current list. |
| Act on a page | Lead with one primary action if there is one. Group neutral shortcuts in `ButtonGroup` with More last. Let the group wrap together. See [Action bar](https://gyrinx.app/n26/design/c/action-bar/). | A gang owner can Hire, Edit and Print. A signed-in reader can Print. [Create gang](https://github.com/gyrinx-app/gyrinx/pull/3845) takes precedence over Search on the list. |
| Act on a section or row | Put a section action by its heading. Put row actions at the end of the row or beside the name when stacked. Use [Action menu](https://gyrinx.app/n26/design/c/action-menu/) for remaining choices. | [Record a battle](https://github.com/gyrinx-app/gyrinx/pull/3849) comes before More. Keep a [regrouped holding](https://github.com/gyrinx-app/gyrinx/pull/3837) visible after saving. Check permissions and the focus destination after removal. |
| Finish a form | For an ordinary form give [FormActions](https://gyrinx.app/n26/design/c/form-actions/) a submit label, pending state and optional Cancel destination or dismiss handler. Use `secondary` for one extra action between Cancel and submit. Use children for a multi-action or recovery footer. Use `CommandActions` for a command with errors and recovery. Keep the main submit last. | [Manage credits](https://github.com/gyrinx-app/gyrinx/pull/3850) keeps the summary with Save. Use Back for an earlier step. Preserve Review or Retry after an uncertain save, even when the original choices have disappeared. |
| Change a number | For a total, use [Field](https://gyrinx.app/n26/design/c/field/) and `Input` with the unit. For a change, show the starting value and result. Enter should save. Reset or removal needs an explicit choice. | Test blank, zero, bounds and the submitted button in [Base rating and Income](https://github.com/gyrinx-app/gyrinx/pull/3836). Distinguish immediate increments from edits that need saving. Keep an Equip line price beside the total and Buy. |
| Find a record | Use `RecordIndex` with `RecordTableControls` for [search, scope, count and rows](https://gyrinx.app/n26/design/c/record-table/). Keep Create separate. Offer one way to clear a failed search. | On [Home, Gangs and Campaigns](https://github.com/gyrinx-app/gyrinx/pull/3902), typing previews loaded rows. Search covers the index. The count names the applied query. Check one result, no matches and a later page. |
| Filter several fields together | Use [FilterForm and FilterChoice](https://gyrinx.app/n26/design/c/filter-form/) above the list. Label fields, then show Apply filters, conditional Clear filters and a count. Keep the submitted state in the URL. | [Gang History, Campaign Log and Battles](https://github.com/gyrinx-app/gyrinx/pull/3855) share this order. Check date bounds and Back. Omit Apply when the list updates immediately. |
| Act on several records | Use `ActionBar` to keep selection, count and actions together above the rows. Use `BulkSelection` for a single scope. Name the scope and account for selections hidden by search. | Authoring lists select shown rows. Notifications select a page. Staged content spans groups. Keep the confirmation tied to the records actually submitted. |

### Where the arrangement changes

- **At the page edge** use the available space in the list. On
  [Home and Gangs](https://github.com/gyrinx-app/gyrinx/pull/3880), keep the
  name and the menu together. The five figures share columns beside the name
  or a full row under it. The sidebar can make Home narrower than the
  viewport. Compare long balances, an unlimited balance and long gang names.
- **Inside a section** put the action beside its description. On the
  [gang sheet](https://github.com/gyrinx-app/gyrinx/pull/3903), Post-battle,
  Pay ransom and Clean House share one right edge. Hire Fighters stays
  prominent. On [Edit and Equip](https://github.com/gyrinx-app/gyrinx/pull/3901),
  Move uses the selected fighter. To the stash becomes the main action if
  there is no other fighter.
- **At a decision** give the player one next action. On
  [Available tables](https://github.com/gyrinx-app/gyrinx/pull/3888), that
  action depends on whether the player can save a selection, create a first
  table or add a missing asset type. Keep Manage in one place.
- **At a price** show what will be charged. A blank amount can mean the
  [starting budget](https://github.com/gyrinx-app/gyrinx/pull/3866) or the
  [listed price](https://github.com/gyrinx-app/gyrinx/pull/3897).
  Preserve an explicit zero. Keep the total beside the action.
- **After filtering** distinguish the visible rows from the whole
  [selection](https://github.com/gyrinx-app/gyrinx/pull/3881). Show how many
  picks are hidden. Clear selection affects them too. A
  [large review](https://github.com/gyrinx-app/gyrinx/pull/3894) must keep
  every selected record through confirmation.

### Keep the task in view

- Use [Section navigation](https://gyrinx.app/n26/design/c/section-nav/)
  when the [roster](https://github.com/gyrinx-app/gyrinx/pull/3972) or
  [campaign](https://github.com/gyrinx-app/gyrinx/pull/3973) keeps all
  sections on one page. Give each visible destination a focus target.
  Return from a battle and check the selected section, scroll position and
  focus. Use tabs when switching panels hides the previous content.
- For [equipment and recruitment](https://github.com/gyrinx-app/gyrinx/pull/3971),
  start with `CatalogueFrame`. Check a closed group, an open group and a
  return from another source with a price entered. Verify that the example
  items and range still describe the filtered results.
- For [search](https://github.com/gyrinx-app/gyrinx/pull/3975) and
  [payment](https://github.com/gyrinx-app/gyrinx/pull/3976), type a real
  query or the maximum amount at 320px with doubled text. Check the first
  and last characters with Clear or the price difference visible.
  [Reject invalid amounts](https://github.com/gyrinx-app/gyrinx/pull/3970)
  before purchase. Keep a blank payment distinct from a free one.

### Next changes, in order

1. **Fit the task.** A fighter's [task links](https://github.com/gyrinx-app/gyrinx/pull/3885)
   stay by the name. [Options](https://github.com/gyrinx-app/gyrinx/pull/3892)
   and [Equip](https://github.com/gyrinx-app/gyrinx/pull/3905) put choices
   before a long card on phones. Test long names against the rating and
   actions. Follow the name into page titles, breadcrumbs and dialogs.
2. **Search and selection.** Compare Player on Add a gang with Type on
   Gangs. Return focus to the trigger after Apply. Check saved links with
   stale options. Keep an immediate range change distinct from a choice
   that needs Apply.
3. **Number editing.** Compare gang and fighter counter dialogs. Separate
   the recorded amount from points contributed by rules. Show the actual
   change at the minimum. Preserve the destination of Enter when Reset
   or Remove is available.
4. **Remove dead ends.** Check a single result on the campaign gang and
   asset tables. Compare pending choices on Manage credits with enabled
   ones. Keep unavailable actions quiet. Mark a rejected field beside its
   explanation and clear the indication when the player corrects it.

Check the same task in both themes, at phone and desktop widths, as a
reader and an owner where permissions differ.

## First priorities

Start with choices that help people find or finish an action on several
screens. Verify the named consumers before changing a shared default.
**Incomplete** means a working implementation has an unresolved or
unverified state. **Duplicated** marks a repeated decision worth sharing.

| Capability | What exists and where it matters | Next change and risk to check |
| --- | --- | --- |
| **Hierarchy and layout · incomplete** | [Section](https://gyrinx.app/n26/design/c/section/) is Cotton. React has `SectionHeading`, `Stack` and `InlineGroup`. [Campaign headings](https://github.com/gyrinx-app/gyrinx/pull/3789) now separate sections from child groups and clear the fixed header. | Compare a new campaign with an active one. Keep the next setup step obvious. Check the empty description panel, competing invitations and setup guidance at phone width. |
| **Data tables · incomplete** | [Sortable table](https://gyrinx.app/n26/design/c/sortable-table/) uses React. The gang table keeps names beside menus. [Holdings](https://github.com/gyrinx-app/gyrinx/pull/3828) now stack on small screens. [Empty tables](https://github.com/gyrinx-app/gyrinx/pull/3778) hide sorting and grouping. | Check whether sorting is useful on a single complete result. Preserve pagination and grouping. Test long names, keyboard access, grouping, ownership changes and Back. Preserve owner-only actions. |
| **Colour, type and focus · incomplete** | [Tokens](https://gyrinx.app/n26/design/tokens/) and [typography](https://gyrinx.app/n26/design/c/typography/) underpin both implementations. Light Lore and Notes tabs on gang cards measured 4.39 to 1. The dark Save fix already covers resting, hover and pressed fills. | Check each fill before changing global colours. Compare tabs on Edit fighter. Follow keyboard focus through buttons, filled links and dark menus. |
| **Fighter decisions · incomplete** | [Model previews](https://gyrinx.app/n26/design/react/model-preview/) compare Cotton cards and React `ModelPreview`. [Narrow labels](https://github.com/gyrinx-app/gyrinx/pull/3795) now leave room for the selected skill and its dismiss control. | Keep dismissal beside its choice. [Keep XP with its target](https://github.com/gyrinx-app/gyrinx/pull/3889). Test long skills, empty gear, stored and unsaved models, and print layout. |
| **Search and selection · incomplete** | [Filter menu](https://gyrinx.app/n26/design/c/filter-menu/) is the React `FilterMenu`. Hire and Equip share `CatalogueFrame`, `SearchBar` and `RangeMenu`. The [count reflects applied choices](https://github.com/gyrinx-app/gyrinx/pull/3785) here and on gang lists. | Compare draft and applied choices beside Price and Clear filters. Check Escape, empty results, disabled choices and returning to a group. |
| **Save and recovery · incomplete** | [Six forms](https://github.com/gyrinx-app/gyrinx/pull/3815) now use `FieldErrorSummary` for field-only failures. The crew editor adds a specific recovery message. | Check the primary action in long forms and dialogs. Preserve inline errors, focus, local edits, Django validation and retry after an uncertain save. |
| **Lists and totals · incomplete** | Dashboard and My gangs use [GangListFigures](https://gyrinx.app/n26/design/c/wealth/) for five read-only values. Tap a label or the unlimited balance for its meaning. Use `GangFigures` for linked values and the roster breakdown on a gang sheet. | Check long balances beside long names. Keep the gang link prominent and keep artwork, ownership and actions with the row. |
| **Navigation · incomplete** | [Site navigation](https://gyrinx.app/n26/design/c/site-nav/) mounts the account menu. React tabs, breadcrumbs, pagination and `QuickSwitcher` cover dashboard, account security, the fighter editor and the gang sheet. | [Narrow headers](https://github.com/gyrinx-app/gyrinx/pull/3782) now keep destinations and sign-in actions within reach. Check long gang names, unread counts and Back after switching between a list and a sheet. |

## Next checks by workflow

| Capability and status | Existing support and application evidence | Next check |
| --- | --- | --- |
| **Spacing, surfaces and icons · incomplete** | [Layout](https://gyrinx.app/n26/design/c/layout/) and icons have React adapters. Cotton card and divider recipes establish grouping. | Inspect label baselines, control height, icon alignment, surface edges and vertical rhythm together on Create gang and Manage credits. Extend a shared role only where both callers need it. |
| **Fields and validation · incomplete** | [Input](https://gyrinx.app/n26/design/c/input/), native select and field errors have paired examples. Cotton checkbox groups and React native choices differ. Switch mounts React. | On Create gang and Settings, check labels, disabled fields and one submitted value before and after scripts load. Compare radio cards with a list before choosing a layout. |
| **Feedback and absence · incomplete** | [Buttons](https://gyrinx.app/n26/design/gallery/?component=button), alert and spinner have React exports. Progress and toast have Cotton examples. | Compare pending and rejected credits with a successful save. Keep an empty roster, no search matches, a failed load and unavailable actions distinguishable. Verify announcements and reduced motion independently of frozen screenshots. |
| **Overlays and sharing · incomplete** | [Action menu](https://gyrinx.app/n26/design/c/action-menu/), roster breakdown, help and sharing mount React. The server dialog also has a React `Dialog` adapter. | Check long menus, drawer dismissal, keyboard return and touch in short windows. Try clipboard fallback on gang and campaign sheets as owner and reader. |
| **Campaign and gang records · incomplete** | [Action facts](https://gyrinx.app/n26/design/c/action-facts/), payment figures and rating receipts have React exports. Stash and post-cycle summary have Cotton entries. | Verify price, consequences and destination together in Equip, post-battle review and history. Check cancelled, pending and paid outcomes. A cycle without eligible gangs intentionally has no summary. |
| **Authoring and media · incomplete** | [Record table](https://gyrinx.app/n26/design/c/record-table/) mounts filters. `RecordIndex` owns a full React listing. Notes and image editing use distinct rich text and picture controls. | In Weapons and Modifiers, keep the scope of Select all shown clear after filtering. Verify empty results, ingest errors, pasted text and read-only output. Load editors only where needed. |
| **Dates · incomplete** | [Datepicker](https://gyrinx.app/n26/design/c/datepicker/) supports calendar ranges. Campaign schedule uses the shared controlled `DateInput`. Campaign log has a local field with a native default value. | Compare clearing, bounds and keyboard behaviour. Preserve the log’s submitted filter values. |
| **Print · incomplete** | [Print lab](https://gyrinx.app/n26/design/print/) exercises Cotton sheets. | Check crew, scenario and gang page breaks and long weapon rows separately from screen overflow. Physical printing is unverified. |

## Evidence to collect on real screens

- **Gang sheets.** The first row aligns fighter cards with the sidebar.
  Preserve the column width when there is one fighter. Check empty, one,
  two and five fighters, a long equipment list, and an active campaign.
  Verify the [live stash](https://github.com/gyrinx-app/gyrinx/pull/3896)
  returns focus after the last item leaves.
- **Hire and Equip.** Check the [available budget](https://github.com/gyrinx-app/gyrinx/pull/3759)
  beside the [total price](https://github.com/gyrinx-app/gyrinx/pull/3810).
  Include unlimited credits, alternate payment sources and discounts.
  [Single lists](https://github.com/gyrinx-app/gyrinx/pull/3825) now omit
  the redundant section tab. Check Back after filtering across sections.
- **Discovery.** Search narrows the dashboard list as you type. Submitting
  moves to the full list. Make that destination clear and check Back and
  Enter for gangs and campaigns.

## Comparing examples

- **Source discovery.** Every entry has a demo and an implementation.
  The [React directory](https://gyrinx.app/n26/design/react/ui/) lists
  imports, props and source links. New React components can use numbered
  TSX examples without a Cotton template. Follow [Filter form](https://gyrinx.app/n26/design/c/filter-form/).
- **Undocumented defaults.** Fifteen kit entries lack a source comment.
  Explain which select supports search when editing the select example.
- **Missing React examples.** Six of 31 compositions now have runnable
  React examples, up from one of 30. Start with
  [Action bar](https://gyrinx.app/n26/design/gallery/?component=action-bar),
  [Form actions](https://gyrinx.app/n26/design/gallery/?component=form-actions)
  or [list figures](https://gyrinx.app/n26/design/gallery/?component=wealth).
  Compare [choice lists](https://gyrinx.app/n26/design/gallery/?level=patterns&compare=1)
  and [form pages](https://gyrinx.app/n26/design/gallery/?level=pages&compare=1)
  side by side. The next useful examples are selecting several items and
  adjusting a counter with contributed points.
- **Intentionally unsupported.** Gallery examples do not exercise real player
  saves. Check permissions, validation and retries in a disposable test
  database.

Update the affected row and scorecard with each shared change. Keep examples
and prop details in the catalogue. Follow the [design checks](testing.md#n26-design-checks)
on the example and a comparable screen in both themes on mobile and desktop.
