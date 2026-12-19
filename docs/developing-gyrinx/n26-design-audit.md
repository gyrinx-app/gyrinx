# N26 design inventory

Find the closest task in the [staff catalogue](https://gyrinx.app/n26/design/)
and on a real screen. Reuse the highest-level component that fits. For
interactions, start with the [React exports](https://gyrinx.app/n26/design/react/ui/).
A Cotton example can mount React for just one control. See
[React workflows](react.md) for commands and recovery and
[form hierarchy](n26-form-hierarchy.md) for editing screens.

The last full [coverage run](n26-design-scorecard.md) used `cd515f256`.
The priorities below also reflect later releases linked in each row.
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
| Know where I am | Keep the current gang or campaign in [site navigation](https://gyrinx.app/n26/design/c/site-nav/). Use `PageFrame`, breadcrumbs and one title. Keep links between tasks near the identity. | Campaign Log, Battles and [Phases & cycles](https://github.com/gyrinx-app/gyrinx/pull/3835) keep the campaign switcher. Check the current task above a long fighter card. |
| Act on a page | Lead with one primary action if there is one. Group neutral shortcuts in `ButtonGroup` with More last. Let the group wrap together. See [Action bar](https://gyrinx.app/n26/design/c/action-bar/). | A gang owner can Hire, Edit and Print. A signed-in reader can Print. [Create gang](https://github.com/gyrinx-app/gyrinx/pull/3845) takes precedence over Search on the list. |
| Act on a section or row | Put a section action by its heading. Put row actions at the end of the row or beside the name when stacked. Use [Action menu](https://gyrinx.app/n26/design/c/action-menu/) for remaining choices. | [Record a battle](https://github.com/gyrinx-app/gyrinx/pull/3849) comes before More. Keep a [regrouped holding](https://github.com/gyrinx-app/gyrinx/pull/3837) visible after saving. Check permissions and the focus destination after removal. |
| Finish a form | For an ordinary form give [FormActions](https://gyrinx.app/n26/design/c/form-actions/) a submit label, pending state and optional Cancel destination. Use `CommandActions` for a command with errors and recovery. Keep the main submit last. | [Manage credits](https://github.com/gyrinx-app/gyrinx/pull/3850) keeps the summary with Save. Use Back for an earlier step. Preserve Review or Retry after an uncertain save, even when the original choices have disappeared. |
| Change a number | For a total, use [Field](https://gyrinx.app/n26/design/c/field/) and `Input` with the unit. For a change, show the starting value and result. Enter should save. Reset or removal needs an explicit choice. | Test blank, zero, bounds and the submitted button in [Base rating and Income](https://github.com/gyrinx-app/gyrinx/pull/3836). Distinguish immediate increments from edits that need saving. Keep an Equip line price beside the total and Buy. |
| Find a record | Use `RecordIndex` with `RecordTableControls` for [search, scope, count and rows](https://gyrinx.app/n26/design/c/record-table/). Keep Create separate. Offer one way to clear a failed search. | [Home, Gangs and Campaigns](https://github.com/gyrinx-app/gyrinx/pull/3863) share the count. Typing previews loaded rows. Search covers the index. Check one result, no matches and a later page. |
| Filter several fields together | Use [FilterForm and FilterChoice](https://gyrinx.app/n26/design/c/filter-form/) above the list. Label fields, then show Apply filters, conditional Clear filters and a count. Keep the submitted state in the URL. | [Gang History, Campaign Log and Battles](https://github.com/gyrinx-app/gyrinx/pull/3855) share this order. Check date bounds and Back. Omit Apply when the list updates immediately. |
| Act on several records | Use `ActionBar` to keep selection, count and actions together above the rows. Use `BulkSelection` for a single scope. Name the scope and account for selections hidden by search. | Authoring lists select shown rows. Notifications select a page. Staged content spans groups. Keep the confirmation tied to the records actually submitted. |

### Next changes, in order

1. **Location.** Compare Edit, Equip and Options on a fully equipped fighter.
   The task links follow a variable amount of content. Switching fighters on
   Options can leave no current link. Keep these routes distinct from the
   Card, Lore and Notes panels on the gang sheet.
2. **Selection scope.** Select a weapon in Authoring, search for another,
   then clear the shown rows. The hidden item still submits. Make the
   remaining scope visible and easy to clear. Preserve the review step.
3. **One primary action.** Compare Available tables with optional tables,
   included tables only and no eligible asset types. Create and Save
   currently compete. Each extra Manage link goes to the same place.
4. **Number and action placement.** Compare Hire and Equip footers on a
   page and in a sheet. Check price entry, Enter, Cancel, errors and retry
   together. Inspect counter steps beside the quantities they change.

Compare each change with a similar screen at phone and desktop widths in
both themes. Check a reader and an owner when permissions differ.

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
| **Fighter decisions · incomplete** | [Model previews](https://gyrinx.app/n26/design/react/model-preview/) compare Cotton cards and React `ModelPreview`. [Narrow labels](https://github.com/gyrinx-app/gyrinx/pull/3795) now leave room for the selected skill and its dismiss control. | Keep dismissal beside its choice and XP beside its target. Test long skills, empty gear, stored and unsaved models, and print layout. |
| **Search and selection · incomplete** | [Filter menu](https://gyrinx.app/n26/design/c/filter-menu/) mounts React. Hire and Equip share `CatalogueFrame`, `SearchBar` and `RangeMenu`. The [count reflects applied choices](https://github.com/gyrinx-app/gyrinx/pull/3785) here and on gang lists. | Compare draft and applied choices beside Price and Clear filters. Check Escape, empty results, disabled choices and returning to a group. |
| **Save and recovery · incomplete** | [Six forms](https://github.com/gyrinx-app/gyrinx/pull/3815) now use `FieldErrorSummary` for field-only failures. The crew editor adds a specific recovery message. | Check the primary action in long forms and dialogs. Preserve inline errors, focus, local edits, Django validation and retry after an uncertain save. |
| **Lists and totals · incomplete** | Dashboard and My gangs use [GangListFigures](https://gyrinx.app/n26/design/c/wealth/) for five read-only values. Tap a label or the unlimited balance for its meaning. Use `GangFigures` for linked values and the roster breakdown on a gang sheet. | Check long balances beside long names. Keep the gang link prominent and keep artwork, ownership and actions with the row. |
| **Navigation · incomplete** | [Site navigation](https://gyrinx.app/n26/design/c/site-nav/) mounts the account menu. React tabs, breadcrumbs, pagination and `QuickSwitcher` cover dashboard, account security and the fighter editor. | [Narrow headers](https://github.com/gyrinx-app/gyrinx/pull/3782) now keep destinations and sign-in actions within reach. Check long gang names, unread counts and Back after switching between a list and a sheet. |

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

- **Gang sheets.** A campaign card with a single link takes the same height
  as a populated neighbour on desktop. Compare a pre-campaign gang with
  active cycle and asset controls before changing the shared card layout.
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
  The next gap is seeing React compositions together in full patterns
  and pages. Add a matching Cotton preview when it helps explain an
  existing implementation.
- **Intentionally unsupported.** Gallery examples do not exercise real player
  saves. Check permissions, validation and retries in a disposable test
  database.

Update the affected row and scorecard with each shared change. Keep examples
and prop details in the catalogue. Follow the [design checks](testing.md#n26-design-checks)
on the example and a comparable screen in both themes on mobile and desktop.
