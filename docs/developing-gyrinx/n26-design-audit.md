# N26 design inventory

Find the closest task in the [staff catalogue](https://gyrinx.app/n26/design/)
and on a real screen. Reuse the highest-level component that fits. For
interactions, start with the [React exports](https://gyrinx.app/n26/design/react/ui/).
A Cotton example can mount React for just one control. See
[React workflows](react.md) for commands and recovery and
[form hierarchy](n26-form-hierarchy.md) for editing screens.

The last full [coverage run](n26-design-scorecard.md) used `3a27bcecd`.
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

Start with what the player is acting on. Keep the control with its object
when the layout wraps. The table gives the preferred arrangement, where
to find it and where it still varies. These are eight decisions to share.
Many already have a component.

| Player task | Default arrangement and starting point | Where to check next |
| --- | --- | --- |
| Know where I am | Keep the current gang or campaign in the [site navigation](https://gyrinx.app/n26/design/c/site-nav/). Use `PageFrame` with breadcrumbs for the parent and a single title for the task. Keep sibling destinations visible under the identity. | Campaign Log and Battles keep the switcher. Phases & cycles loses it. Fighter Edit, Options and Equip place the same destinations below different amounts of equipment. Compare them with a fully equipped fighter. Lists and creation pages can use generic navigation. |
| Act on a page | In the heading, lead with the main action when there is one. Keep the short, neutral shortcuts together and put More last. Let the group wrap as a unit. See [Action bar](https://gyrinx.app/n26/design/c/action-bar/) and the gang sheet. | The owner can Hire, Edit and Print. A reader may only be able to Print. Preserve that difference. Compare Create gang with Search on the index and avoid two competing primary actions. |
| Act on a section or row | Put a section action beside its heading. Put row actions at the end of the row, beside its name when stacked. Use [Action menu](https://gyrinx.app/n26/design/c/action-menu/) for the remaining choices. | Campaign Battles puts the menu before Record a battle. In Gangs and Holdings, check who can act, where focus returns after a save or removal and what stays visible on a short phone. |
| Finish a form | Use `CommandActions` in a command workflow or [Form actions](https://gyrinx.app/n26/design/c/form-actions/) with Cancel, optional alternatives and a trailing submit. Cancel links to a known page or dismisses a dialog. Enter in a field should invoke the main submit. | Credits, Edit holding and Edit asset type reverse the pair. Equip changes the order between page and sheet. Keep Back for an earlier step, and Review or Retry for uncertain saves. Check which named submitter actually reaches Django. |
| Change a number | Use [Field](https://gyrinx.app/n26/design/c/field/) and `Input` with a visible unit for a total. For a signed change, show the starting value and result. Keep reset and removal explicit. | Compare Base rating, manual income and the fighter adjustment dialog. Test blank, zero, bounds and Enter. Keep immediate increments distinct from draft changes. Line prices in Equip stay aligned with the total and Buy. |
| Find a record | Put [Search](https://gyrinx.app/n26/design/c/search-bar/), optional filters and the result count above the rows. Start with `RecordIndex` and `RecordTableControls`. Offer one way to clear a failed search. | Home repeats the Gangs and Campaigns list structure. Compare “1 gang” with “1 of 1 gangs”. Typing previews loaded rows. Submitting searches the index. Keep the destination clear. Hire and Equip share `CatalogueFrame` and currently offer two resets on no match. |
| Filter several fields together | Keep labelled fields, Apply filters, conditional Clear filters and a result summary together above the list. Use the Campaign Log GET form as the reference. Restore submitted values from the URL. | Battles uses Apply and Clear. Gang history uses Filter and Clear. Share the layout and vocabulary while preserving date bounds and Back. Live searches need no Apply button. |
| Act on several records | Keep `BulkSelection`, the selected count and the actions together above the affected rows. Name the scope of Select all. | Compare authoring lists, staged content and notifications. Visible rows, a page and all groups have different scopes. Keep hidden selections explicit after filtering and preserve confirmation for destructive actions. |

### Rollout order

1. Protect the default submit in number editors and keep the current campaign
   visible throughout its child pages. Check real requests in a test database.
2. Share the action arrangements in React. Start with the gang toolbar and
   ordinary form footers. Compare an owner and a reader, then check disabled,
   pending, failed and successful saves.
3. Reuse the list frame and filter form. Test an unfiltered list, one result,
   no results and page two. Then check selection across filters.
4. Revisit the fighter workspace with short and long cards. Keep route changes
   distinct from local Card, Lore and Notes tabs.

When a task needs a different arrangement, explain what changes for the
player, such as scope, permissions or when a write takes effect. Check the
closest existing screen beside the changed one at phone and desktop widths
in both themes.

## First priorities

Start with choices that help people find or finish an action on several
screens. Verify the named consumers before changing a shared default.
**Incomplete** means a working implementation has an unresolved or
unverified state. **Duplicated** marks a repeated decision worth sharing.

| Capability | What exists and where it matters | Next change and risk to check |
| --- | --- | --- |
| **Hierarchy and layout · incomplete** | [Section](https://gyrinx.app/n26/design/c/section/) is Cotton. React has `SectionHeading`, `Stack` and `InlineGroup`. [Campaign headings](https://github.com/gyrinx-app/gyrinx/pull/3789) now separate sections from child groups and clear the fixed header. | Compare a new campaign with an active one. Keep the next setup step obvious. Check the empty description panel, competing invitations and setup guidance at phone width. |
| **Data tables · incomplete** | [Sortable table](https://gyrinx.app/n26/design/c/sortable-table/) uses React. The gang table keeps names beside menus. [Holdings](https://github.com/gyrinx-app/gyrinx/pull/3828) now stack on small screens. [Empty tables](https://github.com/gyrinx-app/gyrinx/pull/3778) hide sorting and grouping. | Check whether sorting is useful on a single complete result. Preserve pagination and grouping. Check that a regrouped holding stays visible above the save message. Test long names, keyboard access, grouping, ownership changes and Back. Preserve owner-only actions. |
| **Colour, type and focus · incomplete** | [Tokens](https://gyrinx.app/n26/design/tokens/) and [typography](https://gyrinx.app/n26/design/c/typography/) underpin both implementations. Light Lore and Notes tabs on gang cards measured 4.39 to 1. The dark Save fix already covers resting, hover and pressed fills. | Check each fill before changing global colours. Compare tabs on Edit fighter. Follow keyboard focus through buttons, filled links and dark menus. |
| **Fighter decisions · incomplete** | [Model previews](https://gyrinx.app/n26/design/react/model-preview/) compare Cotton cards and React `ModelPreview`. [Narrow labels](https://github.com/gyrinx-app/gyrinx/pull/3795) now leave room for the selected skill and its dismiss control. | Keep dismissal beside its choice and XP beside its target. Test long skills, empty gear, stored and unsaved models, and print layout. |
| **Search and selection · incomplete** | [Filter menu](https://gyrinx.app/n26/design/c/filter-menu/) mounts React. Hire and Equip share `CatalogueFrame`, `SearchBar` and `RangeMenu`. The [count reflects applied choices](https://github.com/gyrinx-app/gyrinx/pull/3785) here and on gang lists. | Compare draft and applied choices beside Price and Clear filters. Check Escape, empty results, disabled choices and returning to a group. |
| **Save and recovery · incomplete** | [Six forms](https://github.com/gyrinx-app/gyrinx/pull/3815) now use `FieldErrorSummary` for field-only failures. The crew editor adds a specific recovery message. | Align ordinary form footers. Preserve inline errors, focus, local edits, Django validation and retry after an uncertain save. |
| **Lists and totals · duplicated** | Dashboard and My gangs each define `Figures` in `DashboardTabs.tsx` and `GangIndex.tsx`. [Wealth](https://gyrinx.app/n26/design/c/wealth/) is Cotton. [Totals now clear View gang and Print](https://github.com/gyrinx-app/gyrinx/pull/3776) on narrow rows. | Share the five read-only figures. Make the gang link more obvious than a secondary campaign link. Keep artwork, ownership, links and permissions with the row. |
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

- **Complete for source discovery.** Every registered entry has a demo and a
  matching Cotton source. The React directory lists imports, props and links
  to the implementation.
- **Undocumented defaults.** Fifteen kit entries lack a source comment.
  Explain which select supports search when editing the select example.
- **Missing comparisons.** [Button](https://gyrinx.app/n26/design/gallery/?component=button)
  has nine examples. [React and Cotton](https://gyrinx.app/n26/design/gallery/?component=button&compare=1)
  shows all nine pairs. Only one of 30 compositions had a runnable React
  example in the full run. Prioritise the action groups and summaries that
  developers currently assemble by hand. Compare a whole action row at one
  width, then check the same actions on a real screen.
- **Intentionally unsupported.** Gallery examples do not exercise real player
  saves. Check permissions, validation and retries in a disposable test
  database.

Update the affected row and scorecard with each shared change. Keep examples
and prop details in the catalogue. Follow the [design checks](testing.md#n26-design-checks)
on the example and a comparable screen in both themes on mobile and desktop.
