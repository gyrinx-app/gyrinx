# Models and Database

Gyrinx uses Django's ORM with PostgreSQL as the database. The application is structured around four main apps, each with distinct responsibilities and model relationships.

## Database Architecture

### Base Models

All application models inherit from `AppBase`, which provides:

```python
# n23/core/models/base.py
class AppBase(HistoryMixin, Base, Owned, Archived):
    objects = HistoryAwareManager()
```

This inheritance chain provides:

- **UUID primary keys** (`Base`)
- **Owner tracking** (`Owned`) - links models to users
- **Archive functionality** (`Archived`) - soft delete capability
- **History tracking** (`HistoryMixin`) - audit trail
- **Custom manager** (`HistoryAwareManager`) - enhanced operations

### Core Model Relationships

```mermaid
graph LR
    subgraph "Content App"
        ContentHouse
        ContentFighter
        ContentEquipment
        ContentWeaponProfile
        ContentSkill
    end

    subgraph "Core App"
        List
        ListFighter
        ListFighterEquipmentAssignment
        Campaign
    end

    List --> ContentHouse
    ListFighter --> List
    ListFighter --> ContentFighter
    ListFighterEquipmentAssignment --> ListFighter
    ListFighterEquipmentAssignment --> ContentEquipment
    ContentEquipment --> ContentWeaponProfile
    ContentFighter --> ContentHouse
    ContentFighter --> ContentSkill
```

## Content App Models

The content app contains the game's static data - official Necromunda rules and equipment.

### Core Content Models

**ContentHouse**

- Represents Necromunda gangs/houses (Goliath, Escher, etc.)
- Links to available fighters, equipment, and house-specific rules

**ContentFighter**

- Base fighter templates (Leader, Champion, Ganger, etc.)
- Defines stats, equipment options, and advancement paths
- Links to house and available equipment lists

**ContentEquipment**

- All equipment items (weapons, armor, gear)
- Complex relationship system with profiles and upgrades
- Cost calculations based on fighter type and house

**ContentWeaponProfile**

- Weapon statistics (range, strength, damage, etc.)
- Multiple profiles per weapon (different ammo types)
- Cost modifiers and availability restrictions

### Supporting Models

- **ContentSkill** - Available skills and their effects
- **ContentRule** - Game rules and special abilities
- **ContentPsykerPower** - Psychic powers and disciplines
- **ContentEquipmentUpgrade** - Weapon modifications and cyberteknika
- **ContentWeaponAccessory** - Weapon attachments (scopes, etc.)

## Core App Models

The core app handles user-created content - lists, gangs, and campaigns.

### List Building Models

**List**

- User-created gang lists for planning and experimentation
- Links to a ContentHouse for validation and options
- Cost calculations and equipment assignments

**ListFighter**

- Instance of a ContentFighter within a user's list
- Can override base costs and stats
- Manages equipment assignments and skill selections

**ListFighterEquipmentAssignment**

- Links a ListFighter to ContentEquipment
- Handles cost overrides, weapon profiles, and accessories
- Supports complex equipment configurations

### Campaign Models

**Campaign**

- Container for narrative campaigns with multiple participating gangs
- Three status phases: pre-campaign, in-progress, post-campaign
- Tracks participating lists, narrative, and summary
- When started, clones all participating lists for campaign-specific tracking

**CampaignAction**

- Records player actions during campaigns
- Supports optional dice rolls (D6)
- Tracks outcomes and results
- Immutable audit log of campaign events

**CampaignAssetType**

- Defines types of assets (e.g., Territory, Relic)
- Singular and plural naming
- Rich text descriptions
- Campaign-specific configuration

**CampaignAsset**

- Individual assets that can be held by gangs
- Links to asset type and current holder
- Supports transfers between gangs
- Full history tracking

**CampaignResourceType**

- Defines countable resources (e.g., Credits, Ammunition)
- Default amounts allocated on campaign start
- Optional `can_go_negative` flag (off by default; not offered on Reputation)
- Rich text descriptions

**CampaignListResource**

- Tracks resource amounts for each gang
- Supports modifications with validation
- Cannot go below zero unless the resource type allows it
- Creates action log entries on changes

## Virtual Models

Gyrinx uses "virtual" models to abstract over different data sources:

```python
class VirtualListFighterEquipmentAssignment:
    """Represents equipment assignment from either:
    - Direct assignment (ListFighterEquipmentAssignment)
    - Default assignment (ContentFighterDefaultAssignment)
    - No assignment (for editing forms)
    """
```

This pattern allows the UI to treat all equipment consistently regardless of source.

## Cost Calculation System

Gyrinx implements a layered cost calculation system:

### Fighter Cost

1. Base ContentFighter cost
2. House-specific overrides
3. Manual user overrides
4. Sum of equipment assignment costs

### Equipment Cost

1. Base equipment cost (from equipment list or trading post)
2. Weapon profile costs (special ammo)
3. Accessory costs (scopes, etc.)
4. Upgrade costs (cyberteknika)

### Implementation

```python
# Costs are calculated dynamically via annotations
fighters = ListFighter.objects.with_calculated_cost()
equipment = ContentEquipment.objects.with_cost_for_fighter(fighter)
```

## Database Migrations

### Development Workflow

```bash
# Create migration after model changes
manage makemigrations content -n "descriptive_migration_name"

# Create empty migration for data changes
manage makemigrations --empty content

# Apply migrations
manage migrate

# Check the working tree, including untracked migration files
./scripts/check_migrations.sh
```

pre-commit runs the same script with `--pre-commit`. It checks the staged
tree. Unstaged edits to tracked files are put aside, and untracked migration
files are hidden for the check, then put back. A migration you have not
staged, left over from another branch, no longer makes this commit fail.
Stage the migration with the model change it belongs to. A manual run does
not pass `--pre-commit`, so it still sees untracked migration files.

### Migration Best Practices

- Use descriptive names for migrations
- Test migrations on production data dumps
- Consider migration dependencies between apps
- Use data migrations for complex transformations. A pytest run uses
  `--nomigrations`, so prove one by calling its function with
  `historical_state(...).apps` from `gyrinx/historical_state.py`. The live
  app registry already includes later fields.

### Rolling deployment safety

The release job upgrades PostgreSQL while the deployed revision still takes
requests. The previous code must also work if traffic rolls back.

```bash
git fetch origin main
./scripts/check_migration_conflicts.sh
# Run only the rolling check
.codex/run.sh manage check_migration_safety --base origin/main
```

Pre-commit and CI Checks run the leaf check and the rolling check. The latter
checks every new project migration by name against the base tree, including
intermediate migrations on parallel branches. It reconstructs the historical
state before each operation. Existing migration files are outside this check.
Keep merged migrations immutable. Ship original migrations before squashing.
A new squash may only replace migrations already present on the base branch.
Otherwise Django can hide operations that a partially upgraded database runs.

- Add nullable columns or use a persistent database default such as
  `models.BooleanField(default=False, db_default=False)`. A Python default
  or a one-off backfill leaves old inserts unprotected. For a required column,
  a new SQL expression default needs review because it can return SQL NULL.
  Show that an insert omitting the column succeeds. When making an existing
  column nullable, delay writing nulls until old readers can handle them.
- For a rename, add the replacement, write both, backfill and switch readers.
  Stop using the old column in a separate release. Check that old inserts
  can omit it. Only drop it once serving and rollback revisions no longer
  reference it.
- New relations can block old deletes. Older Django revisions cannot collect
  referencing rows from an unfamiliar table. Delay creating those rows until
  serving and rollback versions understand the relation.
- Review changes to types, nullability, constraints and indexes, including
  implicit foreign-key indexes. Build large indexes concurrently. Review
  non-atomic migrations for restart after a partial commit.

For a justified exception, copy the exact label inside the diagnostic's
brackets into the generated Migration class. Give each operation its own
evidence. For example, after a state-only removal, the later database drop
could have this review in its migration.

```python
rolling_review = {
    "1 RunSQL Raw SQL operation": {
        "rollout": "Release 42 stopped selecting legacy_code. All earlier workers drained.",
        "rollback": "Release 42 is the oldest rollback target. Its insert and read passed without legacy_code.",
    },
}
```

Use real release references and verification results. Reviewers must check
the evidence and actual operation body. The command checks for both entries
and rejects stale labels. It cannot verify the claims or interpret arbitrary
SQL, Python, or separate database and state operations. A label can stay the
same when code changes. Renew the review when editing an operation.

Migration Watch also runs main's ORM against the upgraded PostgreSQL database
after replaying real migrations. It reads an N23 list and exercises an N26
counter-based ModelCheck insert, update and read in a rolled-back transaction.
Run `manage shell --no-imports < scripts/check_previous_application.py` from
the previous checkout against a disposable upgraded database. Migration Watch
reports separately from required CI Checks. These examples cannot prove
compatibility for all data, old readers of new rows, lock duration or task
delivery. Rehearse risky changes on a representative clone.

### Parallel branches and the migration graph

Django normally refuses to run while an app has two leaf migrations and asks
for a merge migration. Gyrinx switches that refusal off (`gyrinx/migration_graph.py`)
and makes `makemigrations` depend on every leaf of the app, so:

- Two branches that each add a migration merge and deploy in any order. Nothing
  is renamed or repointed. `migrate` applies every unapplied migration in
  dependency order, which is all correctness needs.
- The next generated migration depends on all the leaves and joins them.
- Always generate the `dependencies` list with `makemigrations`. A hand-typed
  list that omits a leaf can put a migration before the state it relies on.

What no graph can see is two branches changing the same model or field, or a
data migration reading what another branch changes. The `Migration watch`
workflow (`.github/workflows/migration-watch.yml`) re-checks every open pull
request with a migration whenever main gains one: it merges the branch into
main, migrates a database to main and then to the merge, runs
`makemigrations --check`, confirms the branch adds one leaf per app
(`manage check_migration_conflicts`), and reads the branch's operations
against those main gained since the branch forked
(`manage check_migration_overlap`). Findings arrive as one comment on the
pull request and a non-required `migration-watch` status.

## Performance Considerations

### Query Optimization

- Use `select_related()` for foreign keys
- Use `prefetch_related()` for many-to-many relationships
- Annotate calculated fields at the database level
- Cache expensive computations

### Database Indexes

Key indexes are automatically created for:

- Foreign key relationships
- UUID primary keys
- History tracking fields
- Frequently queried fields

### Example Optimized Queries

```python
# Efficient list loading with all relationships
lists = List.objects.select_related(
    'content_house', 'owner'
).prefetch_related(
    'listfighter_set__content_fighter',
    'listfighter_set__equipment'
)

# Annotated cost calculations
fighters = ListFighter.objects.annotate(
    total_cost=F('base_cost') + F('equipment_cost')
)
```

## Testing Database Models

### Model Tests

```python
@pytest.mark.django_db
def test_list_fighter_cost_calculation():
    house = ContentHouse.objects.create(name="Test House")
    fighter = ContentFighter.objects.create(
        name="Test Fighter",
        cost=100,
        house=house
    )

    list_fighter = ListFighter.objects.create(
        content_fighter=fighter,
        list=test_list
    )

    assert list_fighter.calculated_cost == 100
```

### Migration Tests

```python
def test_migration_preserves_data():
    # Test that migrations don't lose or corrupt data
    # Particularly important for complex schema changes
```

## Schema Evolution

### Adding New Models

1. Create model in appropriate app
2. Inherit from `AppBase` for standard functionality
3. Add relationships carefully to avoid circular imports
4. Create migration and test with existing data

### Modifying Existing Models

1. Consider backward compatibility
2. Use database migrations for schema changes
3. Use data migrations for data transformations
4. Test on production data dump

### Deprecating Models

1. Mark as deprecated in docstrings
2. Remove from admin and forms first
3. Keep model for historical data access
4. Eventually remove with major version bump
