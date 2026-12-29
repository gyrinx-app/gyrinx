# Testing

Gyrinx uses pytest for testing with Django integration. Tests are organized by app and follow consistent patterns.

## Running Tests

### Local Testing

```bash
# Prefer this worktree's interpreter so PATH cannot pick a sibling checkout
.venv/bin/python -m pytest

# Run tests for specific app
.venv/bin/python -m pytest n23/core/tests/
.venv/bin/python -m pytest n23/content/tests/

# Run specific test file
.venv/bin/python -m pytest n23/core/tests/test_models_core.py

# Run specific test function
.venv/bin/python -m pytest n23/core/tests/test_models_core.py::test_list_creation

# Run with verbose output
.venv/bin/python -m pytest -v

# Run with coverage
.venv/bin/python -m pytest --cov=gyrinx
```

### Full Test Suite

```bash
# Build React assets, then run the full suite against local Postgres
./scripts/test.sh

# Or build the React assets once and invoke pytest directly. pyproject.toml
# already sets -n auto, so this runs in parallel by default. The exporter
# needs the worktree venv on PATH.
PATH="$PWD/.venv/bin:$PATH" npm run js
# Codex: .codex/run.sh npm run js
.venv/bin/python -m pytest

# Continuous test runner
ptw .
```

CI runs the suite against a GitHub Actions service container Postgres in two
jobs — see [.github/workflows/test.yaml](https://github.com/gyrinx-app/gyrinx/blob/main/.github/workflows/test.yaml).

### Paging for failures on main

The `page-on-main-failure` job sends an incident.io alert when `test` (required)
or `test-full` fails on a push to `main`. It waits for both jobs and sends one
alert listing the failed suites, commit and Actions run link. Pull requests,
merge queue runs and failures confined to `fresh-database` do not page.
The payload retains its existing `core` label for the required `test` job and
`full` label for `test-full`. A companion or full-suite verification failure
can therefore appear under the required-job label.

Store the HTTP alert source's bearer token in the repository Actions secret
`INCIDENT_IO_ALERT_TOKEN` (Settings → Secrets and variables → Actions).
The webhook URL is configured in `test.yaml`. A missing token or rejected
webhook request fails the paging job, making delivery failures visible.

Alerts are deduplicated by repository and test run ID, so delivery retries
and reruns of the same failing run share an alert. Each new failing run
creates a separate alert. Successful runs do not automatically resolve
previous alerts.

To test the real webhook and paging route after merging the workflow:

1. Open **Actions → Tests → Run workflow** and select `main`.
2. Check **Send a real test page via incident.io** and choose the simulated
   failing suite (`core`, `full` or `both`).
3. Run the workflow. Only the paging job runs; the suites and database job
   are skipped. It sends a `[TEST] Gyrinx test paging` alert with
   `test_alert: true` metadata using the same token, webhook, service,
   environment and delivery code as real failures. Its deduplication key
   uses a separate `ci-test` prefix.
4. Check that the paging job succeeds and the alert reaches the expected
   on-call recipient, then resolve the test alert in incident.io.

The manual run sends a real page using the alert source's routing rules.
On `main`, leaving the send checkbox unchecked skips every job and sends
nothing. Manual runs on other branches or tags execute the test and database
jobs and send no paging test alert. This keeps a manual run on a pull request
branch from satisfying the required `test` check without running the suite.

### Full-suite CI and focused local checks

Every normal CI run splits the entire suite across the existing `test` and
`test-full` jobs, using four workers per runner. Each collects everything and
assigns whole modules deterministically to one shard. Pull requests are gated
on `test`, which waits for its companion to succeed in the same workflow
attempt and verifies that their manifests cover every collected case exactly
once. Core and changed tests are included in that complete collection.

The two-shard layout moves five expensive modules to shard zero to balance
execution time. The assignments live in `gyrinx/suite_shards.py` and are shared
by pytest and the manifest verifier. Other modules, including new files, keep
using the hash of their path. Other shard counts use the original hash layout.
The comments beside the assignments link to the CI timing evidence used to
choose the moves; no timing download is needed to run or verify a shard.

Missing or stale artifacts, mismatched revisions or collections, failed
workers and incomplete execution fail the required check. Rerun all jobs when
retrying a shard or verification failure; artifacts from a previous attempt
cannot satisfy the gate. A new PR push cancels all obsolete jobs together.
Main and merge-queue runs have separate concurrency groups.

For a faster focused local check, use the core marker:

```bash
# Run the critical subset locally
.venv/bin/python -m pytest -m core
```

`core` marks the tests that must never break: fundamental behaviour, a few
end-to-end flows in each edition, and the safety and performance checks (CSRF,
admin login, the state machine, the task queue, the query-count snapshots). A whole file opts in with a module-level mark:

```python
pytestmark = [pytest.mark.django_db, pytest.mark.core]
```

Keep the set small — the job checks it stays between the bounds set in
`test.yaml`, so it cannot quietly grow back into the full suite. A test that
covers a critical flow belongs in it; a test that covers one page or one
edge case does not. The bound counts the tests marked core on the branch,
so a main suite sitting on `CORE_SUITE_MAX` fails the next pull request
that marks another test core. `scripts/check_core_suite_bounds.py` warns when the
count is within 50 of the cap; raise the bound (or unmark tests) before
that happens.

For a focused local run that also includes the branch's changed tests, use
`scripts/changed_test_paths.py`: it lists the test files the change added or
modified, the directory of any changed `conftest.py`, and the trees whose
conftest imports a changed fixtures module. The root conftest reads that list
from `GYRINX_CHANGED_TEST_PATHS` and marks those tests `core` too. To see what
a branch would pull into that subset:

```bash
scripts/changed_test_paths.py origin/main
```

### N26 design checks

The Django suite renders every registered component and checks each demo against
its source. For changes to shared styles, controls or layouts, also compare the
rendered examples and real player pages. The **N26 design** workflow captures a
focused set on pull requests touching `n26/`, shared `gyrinx/` code or the
build and test inputs listed in `.github/workflows/n26-design.yml`. Images and
measurements are available for 14 days. Run it manually with **full** to
cover the whole catalogue. CI checks the
current revision. Compare pixels separately using matching local runs or the
downloaded artifacts.

For a local comparison, use a clean worktree with the normal project setup.
Run the following on the target revision first, then on your change using a
fresh output directory such as `screenshots/after`. In Codex, prefix Python,
pytest and npm commands with `.codex/run.sh`.

```bash
source .venv/bin/activate
playwright install --only-shell chromium
npm run js
npm run css-n26
N26_DESIGN_CAPTURE=screenshots/before python -m pytest -n 0 -s n26/tests/test_design_browser.py
```

Set `N26_DESIGN_FULL=1` on both runs for all components, gallery destinations
and a 768px viewport. Both modes cover light and dark at 375px and 1440px,
including the gang sheet, Hire, a campaign and a rejected credit adjustment in an
isolated test database. The browser uses a fixed clock, local assets and system
fallback fonts. Compare on the same OS with the same browser and installed
fonts. Each capture directory records the Playwright Chromium version.

```bash
python scripts/compare_n26_design.py screenshots/before screenshots/after logs/review
```

Open `logs/review/index.html`. Exit 0 means all PNG pixels match,
1 means a change needs review, and 2 means invalid input. Inspect every change,
including additions, removals and resizes. Explain intentional differences in
the PR and check the affected workflow at actual size. Keep captures outside Git.

Each viewport's `measurements.json` records computed colours, gaps, control
dimensions, typography, overflow and axe findings. Axe checks the demo canvases
or main content. New page overflow and axe violations fail the player workflow
checks. The allowances in `check_workflow` identify each known control by page,
theme, rule and label. Linux fallback fonts put the gang link too close to the
owner link in the campaign table. At 375px the Linux scrollbar gutter also
leaves the gang screen 5px too wide. Remove these allowances as fixes land.
The gallery includes incomplete controls and counterexamples.
Review its findings, incomplete checks and controlled scroll regions in context.

Run `npm run lint:n26-design` for the React ratchet. Its `-- --report` mode
lists source locations and dynamic expressions for inspection. The report
alone does not enforce the baseline.

### Per-Worktree Testing

Each worktree has its own database and its own `.venv`. The session hook
automatically sets `DB_NAME` so tests target this checkout's database. Invoke
pytest as `.venv/bin/python -m pytest` from the worktree you mean: a sibling
worktree's `pytest` on PATH imports that checkout's code and fails with
phantom errors. The root conftest refuses to start when it detects that
mismatch. Two pytest runs in the same worktree also share `test_<DB>_gwN`
names. pytest holds `logs/pytest.lock` for the session, and a
second process exits immediately with the pid that holds it. Wait for that
process, then run one suite. Workers from `-n` are part of the same run and
do not take a second lock.

pytest-django creates a test database only for tests that request one
(`django_db`, the `db` fixture, or a Django `TestCase`). A file with none of
those leaves the connection on `DB_NAME`. The session fixtures that seed
`ContentStat` and the Fighter statline type, and the one that warms the
content-type cache, return before opening a connection in that case. They
still seed the test database when any test in the session needs it. A plain
pytest run on a fresh worktree therefore does not fail with
`relation content_contentstat does not exist`, and it does not insert
ContentStat rows into the dev database.

On a shared Postgres cluster, prefer `-n 4` while another agent is testing.
`out of shared memory` during schema creation, on a cluster that already has
`max_locks_per_transaction = 256`, means those other workers are still creating
tables. Wait for them to finish, then rerun with `-n 4`. Without `--reuse-db`
each run drops and recreates its own test databases, so a run that failed
part-way leaves nothing to clean up.

Do not raise the lock limit again. A machine whose cluster is still on the
default of 64 needs `./scripts/setup-local-postgres.sh` instead; that script
sets 256.

## Test Organization

### Directory Structure

```
gyrinx/
├── content/tests/
│   ├── fixtures/          # Test data fixtures
│   ├── test_content.py     # Content model tests
│   ├── test_equipment.py   # Equipment-specific tests
│   └── ...
├── core/tests/
│   ├── test_models_core.py # Core model tests
│   ├── test_views.py       # View tests
│   ├── test_forms.py       # Form tests
│   └── ...
└── conftest.py             # Global pytest configuration
```

### Test Patterns

#### Database Tests

All tests that use the database must be marked with `@pytest.mark.django_db`:

```python
import pytest
from django.contrib.auth.models import User
from n23.core.models.campaign import Campaign


@pytest.mark.django_db
def test_campaign_creation():
    user = User.objects.create_user(username="testuser", password="testpass")
    campaign = Campaign.objects.create(name="Test Campaign", owner=user, public=True)
    assert campaign.name == "Test Campaign"
    assert campaign.owner == user
```

#### View Tests

Use Django's test client for testing views:

```python
@pytest.mark.django_db
def test_campaign_detail_view():
    client = Client()
    user = User.objects.create_user(username="testuser", password="testpass")
    campaign = Campaign.objects.create(name="Test", owner=user, public=True)

    response = client.get(f"/campaign/{campaign.id}/")
    assert response.status_code == 200
    assert "Test" in response.content.decode()
```

#### Model Tests

Test model methods, validation, and relationships:

```python
@pytest.mark.django_db
def test_list_fighter_cost_calculation():
    # Test that fighter costs are calculated correctly
    # including equipment assignments
    pass
```

#### Background Task Tests

By default (eager mode) `task.enqueue()` runs the task synchronously, so a test can enqueue and then assert on the effect. To exercise Pub/Sub-like adverse conditions — duplicate delivery, transient failure, message loss — add the `task_queue` fixture, which flips the backend to `manual` mode and lets the test drive delivery:

```python
@pytest.mark.django_db
def test_cost_change_is_idempotent(task_queue, ...):
    with task_queue.capture():        # fire the on_commit enqueue
        change_content_cost(...)
    task_queue.deliver_all()          # deliver once
    task_queue.redeliver_last()       # at-least-once duplicate
    assert ...                        # effect applied exactly once
```

See [How-to: Test Redelivery, Failure, and Message Loss](../how-to-guides/task-framework.md#test-redelivery-failure-and-message-loss-the-task_queue-fixture) for the full fixture API.

## Test Configuration

### Static Files

Tests are configured to use `StaticFilesStorage` instead of `CompressedManifestStaticFilesStorage` to avoid manifest issues during testing. This is handled in `conftest.py`.

### Database

Tests use a separate test database created by pytest-django. In local development, each worktree has its own database (`gyrinx_wt_{hash}`) and its own set of test databases. The schema is rebuilt from current model definitions on every run via `--nomigrations` (configured in `pyproject.toml`), so model changes are picked up automatically. Pass `--reuse-db` explicitly if you want to skip the rebuild for a tight focused-test loop — be aware this reintroduces the stale-schema risk if you then change a model.

`--nomigrations` also stops `MigrationLoader` from reading migration files. `django.apps.apps.get_model(...)` is therefore the current model: it already has a field a migration is about to add, and its field order can differ from the historical declaration. A test of that declaration uses `historical_state` in `gyrinx/historical_state.py` and passes `.apps` into the migration function. The helper does not apply the migrations. Name every node the state should include when an app has more than one leaf.

```python
from gyrinx.historical_state import historical_state

state = historical_state([("library", "0128_battle_xp_action_allowances")])
slot = state.apps.get_model("library", "Slot")
```

### Fixtures

Use fixtures for common test data:

```python
@pytest.fixture
def sample_user():
    return User.objects.create_user(username="testuser", password="testpass")


@pytest.fixture
def sample_campaign(sample_user):
    return Campaign.objects.create(name="Test Campaign", owner=sample_user, public=True)
```

## Writing Good Tests

### Test Naming

- Use descriptive test names that explain what is being tested
- Follow the pattern: `test_<what>_<condition>_<expected_result>`

### Test Structure

Follow the Arrange-Act-Assert pattern:

```python
def test_campaign_creation():
    # Arrange
    user = User.objects.create_user(username="testuser", password="testpass")

    # Act
    campaign = Campaign.objects.create(name="Test", owner=user, public=True)

    # Assert
    assert campaign.name == "Test"
    assert campaign.owner == user
```

### Test Coverage

- Test happy paths and edge cases
- Test model validation and constraints
- Test view permissions and responses
- Test form validation
- Test complex business logic

### Performance

- Use `pytest-django`'s database optimization features
- Avoid unnecessary database hits in tests
- Use factories or fixtures for test data creation

## Integration with CI/CD

Tests are automatically run in GitHub Actions on every pull request and push to main. The test suite must pass before code can be merged.

### Type checking

`uv run ty check` type-checks first-party Python by default. `[tool.ty.src]
include` in `pyproject.toml` is the package roots `n26`, `n23`, `gyrinx`, and
`analytics`. A new module under those roots is checked with no edit to that
list. Pre-commit runs `.venv/bin/ty check --python .venv` with
`pass_filenames: false` and `always_run: true`. The `ci-checks` job runs
`uv run ty check` on every pull request. Both check `[tool.ty.src]` with no
changed-file filter.

`exclude` wins over `include`. `respect-ignore-files` stays at ty's default
(`true`), so a `.gitignore` rule still keeps generated trees out. Rule
severities stay at ty's defaults. Fix a diagnostic in the file. Suppressions
use a scoped `# ty: ignore[rule-code]` comment only. A bare `# ty: ignore`
is unused. Keep each suppression narrow, for a Django stub or descriptor
gap.

`ty` 1.4.0 reads the installed `django-stubs` 6.1.3 package directly. The
mypy plugin is not configured. Field descriptors, `Manager`, and `QuerySet`
come from those stubs. `get_object_or_404`, `Subquery`, and `Exists` accept
a model class, a `Manager`, or a `QuerySet`.

`HistoryAwareManager` and the content `ContentManager` classes are generic
`Manager` subclasses. `HistoryAwareManager`'s second type parameter is the
queryset `filter()` returns. A subclass passes its own queryset when that
queryset extends `HistoryAwareQuerySet`, so the subclass methods stay
visible. Their queryset helpers (`create_with_user`, `delete_with_user`,
`in_default_pack`, `unarchived`, and the rest) are methods on the manager
and return the matching `QuerySet`. A class-body `objects = SomeManager()`
is a descriptor, and ty then rejects a subclass annotation of `objects`.
Abstract bases therefore annotate `objects: Manager[Self]` and assign the
manager only when `TYPE_CHECKING` is false, so each concrete model
specialises `Self`. A model with its own manager annotates `objects` as
that manager class.

`gyrinx.typed_manager` still names contracts django-stubs does not infer on
its own, including some reverse relations. Do not assign those classes as
managers. Prefer a real `Manager` or `QuerySet` subclass, or
`RelatedManager` under `TYPE_CHECKING`, when a queryset has to be passed to
Django. `read_annotation` reads a `QuerySet.annotate` value from the
instance dict, because that value is not a model field. django-stubs
declares `DoesNotExist` as `Final` on `Model`, so a subclass must not
annotate it again. Use `TYPE_CHECKING` only when a runtime import cycles.

Every Django app in `INSTALLED_APPS` lives under `n26`, `n23`, or `gyrinx`
(`n26.core`, `n26.library`, `n26.designsystem`, `n23.core`, `n23.content`, and
the `gyrinx.*` apps, including `gyrinx.devserver`). `analytics` is the
warehouse dashboard package. `scripts/` is tooling, so it is outside `include`.

`[tool.ty.src] exclude` keeps these groups out of the check:

- `**/migrations/**` — historical, generated migration modules. The group
  stays excluded.
- `**/tests/**` and `**/test_*.py` — test modules. Clean modules stay in the
  group. A `tests.py` or `conftest.py` outside a `tests/` directory does not
  match these patterns, so `uv run ty check` includes it.
- `analytics` — third-party stub limits (streamlit, pandas, plotly). All 9
  modules fail. sqlalchemy does not resolve in that package either. This is
  the warehouse tree, not the `gyrinx.analytics` Django app.

Two non-application files stay in `[tool.ty.src] exclude` after those
groups: `n26/designsystem/tests.py` and
`n26/frontend/tooling/export_cotton_recipes.py`. Application backlog
exclusions remaining: 0. Those two entries are files, not directory globs,
so a new application file is always checked. On ty 1.4.0 with django-stubs
6.1.3, `uv run ty check -v` reports `Indexed 793 file(s)`: 393 under `n26`,
228 under `n23`, and 172 under `gyrinx`. A warning fails the check.

### Reading a failed job while the run is still going

`gh run view --log-failed` waits until every job in the workflow run has
finished. A completed job (for example the required `test` job) already
exposes logs on `GET .../actions/jobs/JOB_ID/logs` while `test-full` is still
running:

```bash
python scripts/fetch_job_logs.py
python scripts/fetch_job_logs.py 2667
python scripts/fetch_job_logs.py --job 108503680591
```

The helper filters for pytest `FAILURES` rather than the Post job cleanup /
container tail. An in-progress job's latest chunk can lag several minutes.
Load the `ci-job-logs` skill. Do not use `gh run view --log-failed` to watch a
run that has not finished.

### Lintern Audit #72 findings

Audit #72 on `main` at `c04fc24e1` looked for one unenforced agent-guidance
rule that a small existing-tool check could cover. No remaining candidate
was worth shipping. The catalogue of landed checks stays in
[`docs/technical-design/rule-checks.md`](../technical-design/rule-checks.md).
Open pull request #4149 already edits that catalogue, so this page records
the skip reasons.

Queued follow-ups stayed blocked:

- Add `@staff_member_required` to `recipes` in `n26/library/views.py` and
  drop the named exception from `n26-staff-views`. Open pull requests
  #4061, #4068, #4075, #4079, and #4082 already edit that views file.
- Name landed checks in `n26/AGENTS.md`. Draft #3311 still edits that file.
- Restrict `n26/core/views/changelog.py` to `ChangelogEntry` and
  `ChangelogEntryTag`. Draft #3306 still edits that view.
- Name `debug-views-404` in `.agents/skills/dev-server/SKILL.md`. Open
  pull requests #2983, #2991, #2997, and #3310 already edit that skill.
- Record `n23-handler-atomic` and the three view-import contracts in
  `docs/technical-design/rule-checks.md`. Pull request #4149 still edits
  that file.

The sweep then skipped these leading candidates:

- Another "does not import views" contract. Guidance states that rule for
  N23 handlers, N23 models, and N26 operations and models. Those three
  contracts already landed. Library, forms, and template tags are not
  named that way. `n26/library/staged.py` also imports
  `n26.core.views.edit`.
- N23 handlers importing forms. `n23/core/handlers/fighter/advancement.py`
  imports `AdvancementTypeForm`.
- Platform code importing N23 views. `gyrinx/pages/drafts/api.py` imports
  `save_upload` from `n23.core.views.upload`.
- Handlers returning a dataclass rather than a dict. `n23/core/handlers/crew.py`
  still returns dicts.
- Every N23 core model inheriting `AppBase`. Through-tables and
  `CampaignContentPack` still subclass `models.Model`.
- `linked-*` rather than `link-*`. Current templates still use `link-*`.
- N23 URL-driven UI with no `change` handler that rewrites a form. Several
  templates still attach those handlers.
- `settings_prod.py` forcing `PubSubBackend`. Already rejected: that
  settings file is rarely edited.
- Decorative-icon `aria-hidden`. Already rejected: most N23 icon tags omit
  it.
- N23 `HistoricalRecords()` on every core model. Already rejected.
- `@traced` on every N23 handler. Already rejected: `handle_fighter_deletion`
  omits it, and the span is not a write invariant.
- `n26/library` verb-to-Spec pairing. Still blocked on the four `create_*`
  verbs.
- Bare `&` in Cotton attributes. Still too noisy.
- `.objects` in `n26/core/effects.py`. Still a weak proxy for the no-query
  rule.

## Common Issues

### Static Files

If tests fail with static file issues, ensure you're not trying to render templates that require collected static files, or run `manage collectstatic --noinput` before testing.

### Database Constraints

When testing models with foreign key constraints, ensure all required related objects are created first.

### History Tracking

When testing models with history tracking, be aware that history records are created automatically and may affect test assertions.
