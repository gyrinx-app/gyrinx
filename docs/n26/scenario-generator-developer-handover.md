# N26 Scenario Generator: developer handover

This document explains how the N26 Scenario Generator is built, so a
developer can maintain or extend it. For what the feature does, see
[scenario-generator.md](scenario-generator.md).

## Design in brief

- **React owns the generator pages.**
  `n26/core/templates/n26/scenario_generator.html` and
  `n26/core/templates/n26/generate_scenario.html` mount the
  `scenario-generator` island. Django still rolls, checks and stores.
  The `battle-detail` island draws the optional battle-creation preview
  with `BattleScenario`. Expandable details use native `<details>`
  elements.
- **Roll in place.** **Generate scenario** sends `generate=1`. The island
  requests JSON and replaces the page props. A native GET remains the
  fallback and redirects to an address that holds the result. A reload
  never rolls again, and **Share** passes the same scenario on.
- **The address carries the result and the choices.** Each result is under
  its table's key, and each choice that is not the default is under
  `<key>_pick`. For example,
  `?deployment_pick=3&side_job_pick=leave&deployment=3&objective=4&crew=4`
  means Deployment was chosen, Side job 1 was left out, and Objective and
  Crew were rolled. `side_jobs=N` holds the number of side job menus when it
  is more than one. **Generate again** keeps the choices and rolls the rest
  again.
- **The content lives in the library and is read by core.**
  `n26/library/models/scenario.py` holds authored tables and entries.
  `n26/library/scenario_tables.py` loads them into a shared catalogue.
  `n26/core/scenarios.py` rolls, checks and describes scenarios.
- **Only the table key and roll are stored.** For a side job, the value
  also names its set, such as `escher-3`. Battles and log notes never
  hold an entry's text. The text is looked up when a page is drawn.
- **Checking is strict.** A supplied component that is not on its table
  refuses the whole scenario. A component left out is valid.

## Files

### New

| File | Purpose |
| --- | --- |
| `n26/library/scenario_tables.py` | Immutable `ScenarioEntry`, `ScenarioTable` and `SideJobSet` display objects; `load_catalogue()` and request-local catalogue reuse. |
| `n26/core/scenarios.py` | `ScenarioResult`, `roll`, `parse`, `results`, `rolls_of`, `describe`, and the log-note helpers. |
| `n26/core/templates/n26/scenario_generator.html` | Mounts the `scenario-generator` React island for a campaign. |
| `n26/core/templates/n26/generate_scenario.html` | Mounts the same `scenario-generator` island outside a campaign. |
| `n26/core/templates/n26/save_scenario.html` | Mounts the `save-scenario` React island. |
| `n26/core/save_scenario_page.py` | `save_scenario_props` and `post_save_scenario`. |
| `n26/core/views/save_scenario.py` | The `save_scenario` view. |
| `n26/frontend/islands/save-scenario/` | The **Save scenario** page body. It mounts `SaveScenario` from `n26/frontend/scenarios/SaveScenario.tsx`. |
| `n26/frontend/islands/scenario-generator/` | The unified generator: `ScenarioGenerator.tsx`, `useScenarioPage.ts`, `ScenarioPicks.tsx`, `ScenarioReroll.tsx` and `ScenarioDialog.tsx`. |
| `n26/core/static/n26/scenarios/deployment-{1..6}.png` | The Deployment maps. |
| `n26/core/migrations/0079_scenario_generator.py` | Adds `Battle.scenario_rolls` and the `SCENARIO_SAVED` log kind. It was regenerated on current main with `makemigrations`. |
| `n26/library/test_scenario_tables.py` | Tests for the content: six entries per table, and that the maps ship. |
| `n26/core/test_scenarios.py` | Unit tests for `scenarios.py`. |
| `n26/tests/test_views_scenario_generator.py` | View tests for generating, saving, permissions and recording a battle. |
| `n26/tests/test_views_scenario_side_jobs.py` | View tests for side job sets: the menus, adding and removing, rolling without repeats, older links, bold text, battles and the log. |
| `n26/frontend/scenarios/` | Shared `SideJobFields`, `useScenarioPicks`, `BattleScenario` and `SaveScenario.tsx`, used by the generator, the save page and battle panels. |

### Changed

| File | Change |
| --- | --- |
| `n26/core/models/campaign.py` | Adds the `CampaignEvent.Kind.SCENARIO_SAVED` kind and the `Battle.scenario_rolls` field (a `JSONField` holding `{key: roll}`). |
| `n26/core/campaigns.py` | `record_battle(..., scenario_rolls=None)` checks and stores the rolls. Adds `save_scenario(rolls, *, name)`. |
| `n26/core/forms.py` | Adds `ScenarioGeneratorForm` (the `<key>_pick` selects, including the side job menus), `ScenarioComponentsMixin` (the hidden component fields) and `SaveScenarioForm`. `BattleForm` uses the mixin when a battle is added. |
| `n26/core/history.py` | Words the `SCENARIO_SAVED` log line. `BATTLE_RECORDED` is unchanged. |
| `n26/core/views/campaigns.py` | `add_battle` reads and checks the rolls. |
| `n26/core/views/scenarios.py` | Holds `scenario_generator`, `generate_scenario` and the shared `_render_generator`. |
| `n26/core/views/battles.py` | The battle page passes `scenario_results`. |
| `n26/urls.py`, `n26/core/views/__init__.py` | Register the two new routes. |
| `campaign.html`, `add_battle.html`, `battle.html` | Provide battle creation, inline generation and the Scenario section. |
| `designsystem/shell/campaign.html`, `demos/view-campaign-sheet/10-sheet.html` | Keep the campaign gallery copies in step with the single **Record battle** action. |

## Routes

| Name | Path | View | Who may use it |
| --- | --- | --- | --- |
| `n26-scenario-generator` | `campaigns/<pk>/scenario/` | `scenario_generator` | Anyone who can read the campaign (`_any_campaign_or_404`). |
| `n26-save-scenario` | `campaigns/<pk>/scenario/save/` | `save_scenario` (GET and POST) | `may_record_campaign`, through `_recording_campaign_or_404`: the arbitrator and accepted players, on a campaign that is not archived. |

Both routes require a signed-in user through `login_required`.
Every redirect is built with `reverse(...)`.

## The shared content catalogue

`models/scenario.py` contains authored `ScenarioTable` and `ScenarioEntry` records.
The migration transfers the seven original tables and 42 entries once, preserving
their legacy aliases and static diagrams. Its frozen source is
`migrations/0130_scenario_content_is_author_editable.py`; runtime content comes entirely from the database.

`load_catalogue(include_staged=False)` reads tables and entries in two queries,
returning immutable display objects. `request_catalogue(request)` reuses one
catalogue through a view, its forms and props. Pass a catalogue into core scenario
helpers to keep rolling, parsing and describing query-free. Campaign history loads
one catalogue for all saved-scenario events.

A catalogue distinguishes offered sets from referenced sets. New choices use
complete, unarchived sets that are live or visible to the current staged-content
reader. Known results resolve retired and staged sets too. Campaign operations
validate eligibility again for new attachments and saves.

`ScenarioEntry.label`, `parts()` and `plain` retain the existing text-formatting
contract. `image_url` resolves either an authored storage upload or the original
static diagram. Django and React consume this same address and alternative text.

Staff use the Scenario tables listing and React-owned editor. Its native POST
forms are generated from specs and write through the authoring verbs. A new set
starts staged; publication validates all six entries, including bulk release.
Entries share the table's release gate. Live corrections update saved results.
Hard deletion is blocked because JSON, log notes and shared URLs are not foreign
keys. Retire a side-job set instead. Primary roles and D6 result identities stay
fixed; authored generator composition is outside this milestone.

## The logic: `n26/core/scenarios.py`

- `roll(keys, rng=None)` rolls a D6 with `Dice.roll(Dice.D6, rng)` for each
  named table. Pass a seeded `rng` in tests.
- `roll_side_jobs(picks, rng=None)` resolves the side job picks in order.
  A named job is kept. A rolled job never repeats another job from the same
  set, unless every job in the set is taken.
- `read_side_job(value)` reads a side job value such as `escher-3`. A bare
  roll, as saved before there were sets, reads as General.
- `parse(mapping)` returns `(results, wrong)`. It reads the value under each
  table's key, then the side job keys. A missing or blank value means the
  table was left out. A value that is not on its table goes into `wrong`.
  Side jobs are numbered by position, so a gap is closed up.
- `ScenarioResult.heading` is "Crew" or "Side job 2 (Escher)", and `value`
  is what is stored: the roll, or `set-roll` for a side job.
- `results(mapping)` is `parse` that returns nothing if anything is wrong.
- `rolls_of(results)` returns `{key: value}`.
- `describe(results)` returns text such as
  `Deployment 6 (Chance Encounter), Crew 2 (Patrol), Side job 1: Escher 3 (Hunt Together)`.
- `history_note(rolls, name)` and `read_history_note(note)` write and read a
  `SCENARIO_SAVED` note, such as `deployment=6,crew=2 Vent ambush`. The name
  may contain spaces.

## Request flows

### Generating

`ScenarioGeneratorForm` binds to `request.GET`.

- Each table's field is `<key>_pick`. Its value is `roll`, `leave` or a roll
  from 1 to 6. A missing value means `roll`.
- Each side job's field is `<key>_pick` too. Its value is blank (choose a
  set, the default), `leave`, a set key to roll on that set, or `set-roll`
  for a named job. Older links' `roll` and bare rolls read as General.
  `side_job_menus()` prepares a persistent set selector and a dependent job
  selector for each slot. Native forms also submit `<key>_set`; changing it
  resets a job from another set to a random roll. Canonical links keep the
  existing encoded `<key>_pick` values.
- The `scenario-generator` island owns both generators' controls through
  `ScenarioPicks`. It uses the shared `SideJobFields` component and
  `useScenarioPicks` hook, also used by `BattleScenario`. Choices, adding
  and removing update local controls and `history.pushState`, preserving
  results and unrelated query parameters. `popstate` restores the controls
  for Back/Forward. No selection reloads the page. Generation requests JSON
  from the same GET address; a native GET remains the fallback.
- Share, Print, Reroll and save/create actions merge current pick parameters
  into their URLs through `useQueryHref`. They subscribe to the shared
  query-change event and Back/Forward, so those actions retain local edits
  while keeping their own results, connection and dialog parameters.
- **Add side job** and **Remove side job** update the island's menus. A
  native GET of `add_side_job` or `remove_side_job=N` still reaches
  `side_job_changes`, which redirects to the updated form.
- A side job's **Reroll** control adds `reroll=<key>` to the address.
  `reroll_dialog` in `n26/core/views/scenarios.py` then gives
  `ScenarioReroll` its props and each side job's `rerollUrl`. The dialog
  requests the address's picks and rolls with `reroll_set`;
  `side_job_changes` passes that to `_rerolled`, which calls
  `reroll_side_job` in `n26/core/scenarios.py` and sets that side job's
  menu to the new set with `with_side_job_set`. A JSON request returns the
  updated page props. A native GET redirects.
- An address with side jobs but no side job menus, such as a battle's **View
  scenario** link or a log link, gets one menu per side job, rolling on its
  set (`_side_job_menus_from_results`). So that a menu set back to **Choose a
  side job set** is not taken for that case, `chosen_picks` then keeps
  `side_jobs` in the address even for one menu.
- `generate()` resolves the scenario.
- Leaving every component out produces a form error. A side job alone is
  enough.
- `chosen_picks()` returns only the choices that are not the default, so
  the link stays short.

When the page draws a result, it uses `parse(request.GET)`. A wrong component
shows an error and no scenario.

### Saving

**Save to log** carries the resolved components and non-default choices to
`n26-save-scenario`.

1. The GET renders `save_scenario.html`, which mounts the `save-scenario`
   React island from `save_scenario_props`. The components ride as hidden
   fields. The form action keeps the choices in its query string, and
   **Cancel** returns to the same scenario with those choices intact.
2. The island posts a JSON command. A native form POST is the fallback.
   `post_save_scenario` validates a required name of up to 200 characters,
   every component on its table, and at least one component.
3. If the form is valid, it calls `CampaignOperation.save_scenario`.
   The operation checks the permission through `_require_recorder`, then
   checks the name and the components again, and writes one `SCENARIO_SAVED`
   event. A JSON retry with the same request key returns the earlier save.
4. Errors re-render the island props, so the name and the scenario stay
   visible. A JSON command returns those errors as JSON.
5. On success a native POST redirects to the generator with the saved
   scenario and the same choices. A JSON command returns that address as
   `nextUrl`. **Generate again** keeps chosen and omitted parts.

### Recording a battle

**Record a battle** links to `n26-campaign-add-battle?deployment=…`.

- `add_battle` uses `parse` on the GET. A wrong component attaches nothing
  and says so.
- `BattleForm` carries the components through `ScenarioComponentsMixin`.
  Hidden fields cannot show errors of their own, so a wrong component
  becomes one error on the form.
- `record_battle` refuses wrong components again, then stores
  `rolls_of(...)` in `Battle.scenario_rolls`.
- The scenario name starts blank. Validation errors keep the hidden
  components and the fields already entered.

## The generator outside a campaign

The N26 menu's **Scenario generator** opens the same generator without a
campaign, for campaign and skirmish play. The campaign's own generator above
keeps its flows and offers the same **Print** as the menu's generator,
through `campaign_print_scenario`. The campaign Battles box offers only
**Record battle**; generation is available inside the battle flow.

### Files

| File | Purpose |
| --- | --- |
| `n26/core/views/scenarios.py` | `scenario_generator`, `generate_scenario`, `save_scenario_to_campaign`, `record_scenario_battle`, `print_scenario` and `campaign_print_scenario`. `_render_generator` builds the page props and any open dialog. |
| `n26/core/campaign_permissions.py` | `recording_campaigns(user)`: the campaigns a reader may record in, by name, by the same rule as `may_record_campaign`. |
| `n26/core/forms.py` | `CampaignChoiceMixin` adds the campaign select. `ScenarioCampaignForm` is a scenario and a campaign; `ConnectScenarioToBattleForm` adds an existing battle scoped to the chosen campaign and a revision for concurrency checks. |
| `n26/core/templates/n26/generate_scenario.html` | Mounts the `scenario-generator` island. |
| `n26/frontend/islands/scenario-generator/ScenarioDialog.tsx` | Creation and connection dialogs; campaign selection loads that campaign's battles with the result retained in the URL. |
| `n26/core/templates/n26/print_scenario.html` | The print page: a bare document with a screen-only toolbar and one `<c-n26.print.card>` per component. |
| `n26/core/templates/n26/_nav.html` | The **Scenario generator** menu item. |
| `n26/tests/test_views_generate_scenario.py` | Generating, printing, the dialogs, saving, recording and permissions. |

### Routes

| Name | Path | View | Who may use it |
| --- | --- | --- | --- |
| `n26-generate-scenario` | `scenario/` | `generate_scenario` | Anyone signed in. |
| `n26-scenario-print` | `scenario/print/` | `print_scenario` | Anyone signed in. A missing or wrong scenario is a 404. |
| `n26-generate-scenario-save` | `scenario/save/` | `save_scenario_to_campaign` (POST) | A campaign from `recording_campaigns`. |
| `n26-generate-scenario-record` | `scenario/record/` | `record_scenario_battle` (POST) | A campaign from `recording_campaigns`. |
| `n26-campaign-scenario-print` | `campaigns/<pk>/scenario/print/` | `campaign_print_scenario` | Anyone who can read the campaign (`_any_campaign_or_404`). |

### Dialogs

**Connect to battle** and **Create a battle** retain `dialog=save` and
`dialog=record` in their URLs. `_render_generator` supplies plain props to
`ScenarioDialog` inside the `scenario-generator` island. **Save to log**
loads `save_scenario` as JSON and draws `SaveScenario` in place. Those
commands post JSON, with a native form POST as the fallback. The connection
list contains only active campaigns the reader arbitrates; creation still
permits accepted participants. The connection endpoint itself accepts any
campaign the reader records in, so players' saves from the battle page reach
`connect_scenario`, which checks the battle.

Changing the connection campaign navigates with the scenario intact, and the
server loads that campaign's active battles in one query. The form scopes the
battle to the selected authorised campaign. Its revision is submitted with the
components. `CampaignOperation.connect_scenario` locks the battle, checks
`may_change_battle_scenario` in `n26/core/campaign_permissions.py` and refuses
stale changes. That rule lets the arbitrator change any battle that is not
archived, and a player whose gang is in the battle change it up to and including
the battle's date while no outcome is recorded. `connect_scenario` changes only
`scenario_rolls`, the revision and the modification time, appending a
`SCENARIO_CHANGED` event. Its note holds the old and new values,
`old|new`, each as `key=value` pairs (`change_note` and `read_change_note` in
`n26/core/scenarios.py`). The log names the entries from the tables as they are
now, through `describe_changes`. It preserves the
battle's name and outcome. Migration `n26.0095_campaign_event_scenario_changed` only adds the new event kind to the field's choices.

`BattleScenario` in the `battle-detail` island supplies an optional compact preview on creation.
Its props, from `n26/core/views/scenario_props.py`, include `sideJobSets`,
`sideJobKeys` and `sideJobLimit`, so it draws the same side job menus
and sends the same `<key>_pick` and `side_jobs` values. Its menus start with one for
each side job the battle or preview already has, rolling on its set, so
**Generate again** keeps them. Its **Reroll** dialog sends the current result
with `reroll=<key>&reroll_set=<set>&format=json`, to the generator for a
preview or to the connection endpoint for a saved battle; both call
`rerolled_rolls`, so the replaced job is never given back. The dialog is drawn in a portal on
`document.body`, because on the battle form `BattleScenario` sits inside the page's
form.
It calls the existing generator with `generate=1&format=json`; rolls are still
chosen on the server. Component validation remains in `BattleForm` and
`record_battle`. A blank battle name is assigned `Battle #N` under the campaign
lock. The battle header shares its canonical battle URL. The scenario panel offers a compact summary, printing
and full-result links. Whoever `may_change_battle_scenario` allows reuses `BattleScenario` on saved battles.
The optional save props supply the battle, campaign, revision and CSRF token.
The existing connection endpoint accepts `generate=1&format=json` with table
picks, generating and attaching in one POST. It removes supplied result values
before applying those picks, including every side job key, so omitted
components and removed side jobs cannot survive from an older result. The response supplies the saved components and updated revision
for later generations. The display changes only after attachment succeeds, so
a refused write preserves the saved result. Pending creation previews block
battle submission until generation finishes. No separate save/discard controls
or page navigation are needed.

### Printing

**Print** links to `n26-scenario-print`, or from a campaign's generator to
`n26-campaign-scenario-print`, with the scenario's components and picks.
Both render through `_print`, and differ only in where **Back to scenario**
leads. The page follows a gang's print: a bare document using `designsystem/app.css`,
with a screen-only toolbar (**Back to scenario** and **Print**, which calls
`window.print()`), inside `<c-n26.print.sheet>`. Each component is one
`<c-n26.print.card>`, so it is never split across a page fold, and is laid
out as on screen: the table, the entry, the die, the description and the
map.

## Existing features reused

- `Dice.roll` from `n26/library/models/slots.py`.
- `<c-n26.share>` (the standard Share control), `<c-n26.die>`,
  `<c-n26.page-header>`, `<c-n26.section>`, `<c-n26.form-page>` and
  `<c-n26.form-section>`, plus the `c-ui` fields, native selects and buttons.
- `campaign_operation`, `CampaignOperation.event`, `_require_recorder`,
  `may_record_campaign` and `_recording_campaign_or_404`.
- The existing `BattleForm` and `record_battle`, and the battle scenario's
  name rule and message.

## Testing

```bash
.codex/run.sh .venv/bin/python -m pytest -n 4 n26/library/test_scenario_tables.py n26/core/test_scenarios.py n26/tests/test_views_scenario_generator.py n26/tests/test_views_generate_scenario.py n26/tests/test_views_scenario_side_jobs.py
```

Run the full N26 suite with `.codex/run.sh .venv/bin/python -m pytest -n 4 n26`. Check
migrations with `manage makemigrations --check`,
`manage check_migration_conflicts` and
`manage check_migration_overlap --base origin/main`.

## Local development

- Start `./scripts/dev.sh` from the dedicated worktree. Use the URL it
  prints and confirm both CSS files are ready. Port 8000 belongs to the
  main checkout.
- Use Node 24, matching CI.
- The worktree database is copied from `gyrinx_main`. If it has no N26
  content, create a test campaign type and gang type with the library's
  authoring functions. Campaigns do not require a feature flag.
- Sign in through the dev-only link printed by
  `.codex/run.sh manage agent_login_url /n26/campaigns/`. Use dedicated
  `agent` or `agent-<purpose>` accounts for local testing.
