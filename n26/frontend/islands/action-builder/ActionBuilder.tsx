import { FighterChoiceDetailsEditor } from "../../ui/FighterChoiceDetailsEditor";
import { useEffect, useId, useRef, useState } from "react";
import {
    Stack,
    Text,
    SectionHeading,
    Button,
    ButtonLink,
    Field,
    Input,
    Checkbox,
    NativeSelect,
    InlineGroup,
    Icon,
} from "../../ui";

type Option = { value: string; label: string };
type RankOption = Option & { counter: string };
type OutcomeOption = Option & { detail: string; choosesFighter?: boolean };
type Price = {
    resource: "credits" | "counter";
    payer: "gang" | "fighter";
    counter: string;
    amount: string;
};
type Change = {
    recipient?: string;
    dice?: string;
    kind:
        | "counter"
        | "picks"
        | "credits"
        | "trade_points"
        | "trade_points_from_counter";
    counter: string;
    mode: "set" | "add" | "subtract";
    amount: string;
    slotType: string;
};
type WeaponModifier = {
    name?: string;
    existing: string;
    kind: string;
    target: string;
    amount: string;
    mode: string;
};
type WeaponGroup = { category: string; trait: string };
type Improvement = {
    name: string;
    required: string[];
    excluded: string[];
    ranks: string[];
    firstRequires: string;
    minimumStat: string;
    minimum: string;
    modifiers: WeaponModifier[];
};
type CheckResult = {
    profile?: string;
    effects?: string;
    clearType?: string;
    status?: string;
    stashEquipment?: boolean;
};
type Outcome = {
    table?: RollTable;
    checkMode?: string;
    onPass?: CheckResult;
    onFail?: CheckResult;
    excludedProfiles?: string[];
    cycleInjuries?: string[];
    conflictingActions?: string[];
    ratingGain?: string;
    includeStash?: boolean;
    weaponGroups?: WeaponGroup[];
    improvements?: Improvement[];
    weaponModifiers?: WeaponModifier[];
    weaponSection?: string;
    bearerType?: string;
    excludedTrait?: string;
    duration?: string;
    eligibilityCounter: string;
    additionalUse: boolean;
    existing: string;
    name: string;
    operation:
        | "augment"
        | "advancement"
        | "changes"
        | "remove_effects"
        | "treat_model"
        | "modify_weapon_profile"
        | "change_fittings"
        | "improve_weapon"
        | "model_check"
        | "roll_for_result"
        | "collect_boon"
        | "record_action"
        | "generate_tactic";
    hostCategory?: string;
    fittingCategory?: string;
    purchaseCollection?: string;
    fittingLimit?: string;
    fighterDetails?: string[];
    medicalCare?: string;
    threshold?: string;
    targetProfiles?: string[];
    restrictProfiles?: boolean;
    recoverCritical?: boolean;
    checkStat?: string;
    checkCounter?: string;
    passAmount?: string;
    failAmount?: string;
    targetSubtypes?: string[];
    excludeRecovery?: boolean;
    unitPrice?: string;
    boonType?: string;
    boonSource?: string;
    boonDice?: string;
    guidance?: string;
    clearCritical?: boolean;
    otherModelType?: string;
    discountCounter?: string;
    excludeCritical?: boolean;
    slotType: string;
    slot: string;
    changes: Change[];
};
type Draft = {
    name: string;
    timing: "recruitment" | "post_cycle";
    requiresEndedCycle: boolean;
    warnSelectedFighterAction: boolean;
    cycleFighterLimit: string;
    acquisitionPrice: string;
    useMode: "paid" | "recruitment" | "rank" | "battle" | "free";
    minimumXp: string;
    prices: Price[];
    rankCounter: string;
    rankTable: string;
    outcomes: Outcome[];
};
export type ActionBuilderProps = {
    draft: string;
    counters: Option[];
    rankTables: RankOption[];
    effectTypes?: Option[];
    medicalCare?: Option[];
    statuses?: Option[];
    effectBundles?: Option[];
    injuryResults?: Option[];
    gangPicklists?: Option[];
    gangPicks?: Option[];
    postCycleActions?: Option[];
    boonTypes?: Option[];
    profiles?: (Option & { shape?: string })[];
    profileStats?: Record<string, string[]>;
    stats?: Option[];
    subtypes?: Option[];
    modelTypes?: Option[];
    equippedRanged?: { weaponSection: string; bearerType: string } | null;
    weaponSections?: Option[];
    purchaseCollections?: Option[];
    weaponCategories?: Option[];
    weaponTraits?: Option[];
    weaponModifiers?: Option[];
    slotTypes: Option[];
    slots: Option[];
    outcomes: OutcomeOption[];
};

const field = "space-y-1.5";
const panel = "rounded-box border border-box-border bg-box p-5";

function Select({
    id,
    value,
    options,
    onChange,
    placeholder,
    labelText,
}: {
    id?: string;
    value: string;
    options: Option[];
    onChange: (value: string) => void;
    placeholder?: string;
    labelText: string;
}) {
    return (
        <NativeSelect
            id={id}
            aria-label={labelText}
            value={value}
            onChange={(event) => onChange(event.target.value)}
        >
            <option value="">{placeholder || "Choose…"}</option>
            {options.map((option) => (
                <option key={option.value} value={option.value}>
                    {option.label}
                </option>
            ))}
        </NativeSelect>
    );
}

function WeaponOutcome({
    outcome,
    options,
    onChange,
    modifiersOnly = false,
}: {
    modifiersOnly?: boolean;
    outcome: Outcome;
    options: ActionBuilderProps;
    onChange: (fields: Partial<Outcome>) => void;
}) {
    const id = useId();
    const preset = options.equippedRanged;
    const [custom, setCustom] = useState(
        !preset ||
            preset.weaponSection !== outcome.weaponSection ||
            preset.bearerType !== outcome.bearerType,
    );
    const rows = outcome.weaponModifiers ?? [];
    const setRow = (at: number, fields: Partial<WeaponModifier>) =>
        onChange({
            weaponModifiers: rows.map((row, i) =>
                i === at ? { ...row, ...fields } : row,
            ),
        });
    return (
        <Stack>
            {!modifiersOnly && (
                <>
                    {preset && (
                        <Field
                            label="Weapon selection"
                            htmlFor={id + "-preset"}
                        >
                            <NativeSelect
                                id={id + "-preset"}
                                value={custom ? "custom" : "ranged"}
                                onChange={(event) => {
                                    const customise =
                                        event.target.value === "custom";
                                    setCustom(customise);
                                    if (!customise) onChange(preset);
                                }}
                            >
                                <option value="ranged">
                                    Equipped ranged weapons
                                </option>
                                <option value="custom">
                                    Choose a section and bearer
                                </option>
                            </NativeSelect>
                        </Field>
                    )}
                    {custom && (
                        <>
                            <Field
                                label="Equipped weapon section"
                                htmlFor={id + "-section"}
                            >
                                <Select
                                    id={id + "-section"}
                                    labelText="Equipped weapon section"
                                    value={outcome.weaponSection || ""}
                                    options={options.weaponSections || []}
                                    onChange={(weaponSection) =>
                                        onChange({ weaponSection })
                                    }
                                />
                            </Field>
                            <Field label="Equipped by" htmlFor={id + "-bearer"}>
                                <Select
                                    id={id + "-bearer"}
                                    labelText="Bearer type in the same gang"
                                    value={outcome.bearerType || ""}
                                    options={options.modelTypes || []}
                                    onChange={(bearerType) =>
                                        onChange({ bearerType })
                                    }
                                />
                            </Field>
                        </>
                    )}
                    <Field
                        label="Exclude weapons that have this trait"
                        htmlFor={id + "-excluded"}
                    >
                        <Select
                            id={id + "-excluded"}
                            labelText="Excluded weapon trait"
                            placeholder="No exclusion"
                            value={outcome.excludedTrait || ""}
                            options={options.weaponTraits || []}
                            onChange={(excludedTrait) =>
                                onChange({ excludedTrait })
                            }
                        />
                    </Field>
                    <Field label="Duration" htmlFor={id + "-duration"}>
                        <Select
                            id={id + "-duration"}
                            labelText="Modifier duration"
                            value={outcome.duration || "next_cycle"}
                            options={[
                                {
                                    value: "next_cycle",
                                    label: "End of next cycle",
                                },
                                { value: "permanent", label: "Permanent" },
                            ]}
                            onChange={(duration) => onChange({ duration })}
                        />
                    </Field>
                </>
            )}
            {rows.map((row, i) => (
                <div
                    key={i}
                    className="space-y-2 rounded-box border border-box-border p-3"
                >
                    <Field
                        label={`Modifier ${i + 1}`}
                        htmlFor={id + "-modifier-" + i}
                    >
                        <Select
                            id={id + "-modifier-" + i}
                            labelText={`Modifier ${i + 1}`}
                            value={row.existing || row.kind}
                            options={[
                                ...(options.weaponModifiers || []),
                                {
                                    value: "stat",
                                    label: "Create characteristic modifier",
                                },
                                {
                                    value: "trait",
                                    label: "Create trait modifier",
                                },
                            ]}
                            onChange={(key) =>
                                setRow(
                                    i,
                                    ["stat", "trait"].includes(key)
                                        ? {
                                              existing: "",
                                              kind: key,
                                              target: "",
                                          }
                                        : { existing: key },
                                )
                            }
                        />
                    </Field>
                    {!row.existing && (
                        <Field
                            label="Modifier name (optional)"
                            htmlFor={id + "-name-" + i}
                        >
                            <Input
                                id={id + "-name-" + i}
                                value={row.name || ""}
                                onChange={(e) =>
                                    setRow(i, { name: e.target.value })
                                }
                            />
                        </Field>
                    )}
                    {!row.existing && (
                        <Field
                            label={
                                row.kind === "trait"
                                    ? "Trait"
                                    : "Characteristic"
                            }
                            htmlFor={id + "-target-" + i}
                        >
                            <Select
                                id={id + "-target-" + i}
                                labelText="Modifier target"
                                value={row.target}
                                options={
                                    row.kind === "trait"
                                        ? options.weaponTraits || []
                                        : options.stats || []
                                }
                                onChange={(target) => setRow(i, { target })}
                            />
                        </Field>
                    )}
                    {!row.existing && row.kind === "stat" && (
                        <InlineGroup>
                            <Select
                                value={row.mode}
                                labelText="Change"
                                options={["improve", "worsen", "set"].map(
                                    (value) => ({
                                        value,
                                        label:
                                            value === "set"
                                                ? "Set to"
                                                : value === "improve"
                                                  ? "Improve by"
                                                  : "Worsen by",
                                    }),
                                )}
                                onChange={(mode) => setRow(i, { mode })}
                            />
                            <Input
                                aria-label="Amount"
                                type="number"
                                min={row.mode === "set" ? undefined : 0}
                                value={row.amount}
                                onChange={(event) =>
                                    setRow(i, { amount: event.target.value })
                                }
                            />
                        </InlineGroup>
                    )}
                    <Button
                        type="button"
                        variant="default"
                        onClick={() =>
                            onChange({
                                weaponModifiers: rows.filter((_, j) => j !== i),
                            })
                        }
                    >
                        Remove modifier
                    </Button>
                </div>
            ))}
            <div>
                <Button
                    type="button"
                    variant="default"
                    onClick={() =>
                        onChange({
                            weaponModifiers: [
                                ...rows,
                                {
                                    existing: "",
                                    kind: "stat",
                                    target: "",
                                    mode: "improve",
                                    amount: "1",
                                },
                            ],
                        })
                    }
                >
                    Add modifier
                </Button>
            </div>
        </Stack>
    );
}

function ReferenceList({
    label,
    values,
    choices,
    change,
}: {
    label: string;
    values: string[];
    choices: Option[];
    change: (v: string[]) => void;
}) {
    const id = useId();
    return (
        <Stack spacing="compact">
            {values.map((value, i) => (
                <InlineGroup key={i}>
                    <Field label={label + " " + (i + 1)} htmlFor={id + i}>
                        <Select
                            id={id + i}
                            labelText={label + " " + (i + 1)}
                            value={value}
                            options={choices}
                            onChange={(v) =>
                                change(
                                    values.map((old, j) => (j === i ? v : old)),
                                )
                            }
                        />
                    </Field>
                    <Button
                        type="button"
                        variant="default"
                        onClick={() => change(values.filter((_, j) => j !== i))}
                    >
                        Remove
                    </Button>
                </InlineGroup>
            ))}
            <div>
                <Button
                    type="button"
                    variant="default"
                    onClick={() => change([...values, ""])}
                >
                    Add {label.toLowerCase()}
                </Button>
            </div>
        </Stack>
    );
}

function FittingFields({
    outcome,
    options,
    onChange,
}: {
    outcome: Outcome;
    options: ActionBuilderProps;
    onChange: (patch: Partial<Outcome>) => void;
}) {
    const id = useId();
    const categories = options.weaponCategories ?? [];
    return (
        <Stack>
            <Field label="Equipment to change" htmlFor={id + "host"}>
                <Select
                    id={id + "host"}
                    labelText="Equipment to change"
                    placeholder="Equipped weapons"
                    value={outcome.hostCategory || ""}
                    options={categories}
                    onChange={(hostCategory) => onChange({ hostCategory })}
                />
            </Field>
            <Field label="Allowed fittings" htmlFor={id + "parts"}>
                <Select
                    id={id + "parts"}
                    labelText="Allowed fittings"
                    placeholder={
                        outcome.hostCategory
                            ? "Choose a category"
                            : "All compatible weapon accessories"
                    }
                    value={outcome.fittingCategory || ""}
                    options={categories}
                    onChange={(fittingCategory) =>
                        onChange({ fittingCategory })
                    }
                />
            </Field>
            <Field label="Purchase list" htmlFor={id + "collection"}>
                <Select
                    id={id + "collection"}
                    labelText="Purchase list"
                    placeholder="Gang stash only"
                    value={outcome.purchaseCollection || ""}
                    options={options.purchaseCollections || []}
                    onChange={(purchaseCollection) =>
                        onChange({ purchaseCollection })
                    }
                />
            </Field>
            <Field label="Warn above this many fittings" htmlFor={id + "limit"}>
                <Input
                    id={id + "limit"}
                    type="number"
                    min="1"
                    placeholder="No limit"
                    value={outcome.fittingLimit || ""}
                    onChange={(e) => onChange({ fittingLimit: e.target.value })}
                />
            </Field>
        </Stack>
    );
}

export function ImprovementFields({
    outcome,
    options,
    fixedScopes,
    onChange,
}: {
    outcome: Outcome;
    options: ActionBuilderProps;
    fixedScopes?: string[];
    onChange: (v: Partial<Outcome>) => void;
}) {
    const id = useId(),
        groups = outcome.weaponGroups || [],
        improvements = outcome.improvements || [],
        traits = options.weaponTraits || [];
    const patch = (index: number, changes: Partial<Improvement>) =>
        onChange({
            improvements: improvements.map((row, i) =>
                i === index ? { ...row, ...changes } : row,
            ),
        });
    return (
        <Stack>
            <Field label="Increase weapon value (¢)" htmlFor={id + "gain"}>
                <Input
                    id={id + "gain"}
                    type="number"
                    min="0"
                    value={outcome.ratingGain ?? "0"}
                    onChange={(e) => onChange({ ratingGain: e.target.value })}
                />
            </Field>
            <label>
                <Checkbox
                    checked={outcome.includeStash !== false}
                    onChange={(e) =>
                        onChange({ includeStash: e.target.checked })
                    }
                />{" "}
                Include weapons in the gang stash
            </label>
            <SectionHeading level={4}>Eligible weapons</SectionHeading>
            {fixedScopes?.length ? (
                <Stack spacing="tight">
                    {fixedScopes.map((scope, i) => (
                        <Text variant="body" key={i}>
                            {scope}
                        </Text>
                    ))}
                    <Text variant="caption">
                        These weapon restrictions are read-only in this editor.
                    </Text>
                </Stack>
            ) : (
                <>
                    {" "}
                    {groups.map((g, i) => (
                        <div className={panel} key={i}>
                            <Stack>
                                <Field
                                    label="Weapon category"
                                    htmlFor={id + "category" + i}
                                >
                                    <Select
                                        id={id + "category" + i}
                                        labelText="Weapon category"
                                        options={options.weaponCategories || []}
                                        value={g.category}
                                        onChange={(category) =>
                                            onChange({
                                                weaponGroups: groups.map(
                                                    (r, j) =>
                                                        j === i
                                                            ? { ...r, category }
                                                            : r,
                                                ),
                                            })
                                        }
                                    />
                                </Field>
                                <Field
                                    label="Required trait"
                                    htmlFor={id + "required" + i}
                                >
                                    <Select
                                        id={id + "required" + i}
                                        labelText="Required trait for category"
                                        placeholder="Any trait"
                                        options={traits}
                                        value={g.trait}
                                        onChange={(trait) =>
                                            onChange({
                                                weaponGroups: groups.map(
                                                    (r, j) =>
                                                        j === i
                                                            ? { ...r, trait }
                                                            : r,
                                                ),
                                            })
                                        }
                                    />
                                </Field>
                                <div>
                                    <Button
                                        type="button"
                                        variant="default"
                                        onClick={() =>
                                            onChange({
                                                weaponGroups: groups.filter(
                                                    (_, j) => i !== j,
                                                ),
                                            })
                                        }
                                    >
                                        Remove category
                                    </Button>
                                </div>
                            </Stack>
                        </div>
                    ))}
                    <div>
                        <Button
                            type="button"
                            variant="default"
                            onClick={() =>
                                onChange({
                                    weaponGroups: [
                                        ...groups,
                                        { category: "", trait: "" },
                                    ],
                                })
                            }
                        >
                            Add weapon category
                        </Button>
                    </div>
                </>
            )}
            <SectionHeading level={4}>Improvements</SectionHeading>
            {improvements.map((row, i) => (
                <details className={panel} key={i}>
                    <Text
                        as="summary"
                        variant="small-label"
                        className="cursor-pointer"
                    >
                        {i + 1}. {row.name || "New improvement"}
                    </Text>
                    <div className="mt-3">
                        <Stack>
                            <Field
                                label={"Improvement " + (i + 1)}
                                htmlFor={id + "name" + i}
                            >
                                <Input
                                    id={id + "name" + i}
                                    value={row.name}
                                    onChange={(e) =>
                                        patch(i, { name: e.target.value })
                                    }
                                />
                            </Field>
                            <ReferenceList
                                label="Required trait"
                                values={row.required}
                                choices={traits}
                                change={(required) => patch(i, { required })}
                            />
                            <ReferenceList
                                label="Excluded trait"
                                values={row.excluded}
                                choices={traits}
                                change={(excluded) => patch(i, { excluded })}
                            />
                            <WeaponOutcome
                                modifiersOnly
                                outcome={{
                                    ...outcome,
                                    weaponModifiers: row.modifiers,
                                }}
                                options={options}
                                onChange={(v) =>
                                    patch(i, {
                                        modifiers: v.weaponModifiers || [],
                                    })
                                }
                            />
                            <ReferenceList
                                label="Trait rank"
                                values={row.ranks}
                                choices={traits}
                                change={(ranks) => patch(i, { ranks })}
                            />
                            {!!row.ranks.length && (
                                <Field
                                    label="Trait required for the first rank"
                                    htmlFor={id + "first" + i}
                                >
                                    <Select
                                        id={id + "first" + i}
                                        labelText="Trait required for the first rank"
                                        placeholder="None"
                                        value={row.firstRequires}
                                        options={traits}
                                        onChange={(firstRequires) =>
                                            patch(i, { firstRequires })
                                        }
                                    />
                                </Field>
                            )}
                            <Field
                                label="Limit a characteristic"
                                htmlFor={id + "stat" + i}
                            >
                                <Select
                                    id={id + "stat" + i}
                                    labelText="Limited characteristic"
                                    placeholder="No limit"
                                    value={row.minimumStat}
                                    options={options.stats || []}
                                    onChange={(minimumStat) =>
                                        patch(i, { minimumStat })
                                    }
                                />
                            </Field>
                            {row.minimumStat && (
                                <Field
                                    label="Minimum value"
                                    htmlFor={id + "min" + i}
                                >
                                    <Input
                                        type="number"
                                        id={id + "min" + i}
                                        value={row.minimum}
                                        onChange={(e) =>
                                            patch(i, {
                                                minimum: e.target.value,
                                            })
                                        }
                                    />
                                </Field>
                            )}
                            <div>
                                <Button
                                    type="button"
                                    variant="default"
                                    onClick={() =>
                                        onChange({
                                            improvements: improvements.filter(
                                                (_, j) => j !== i,
                                            ),
                                        })
                                    }
                                >
                                    Remove improvement
                                </Button>
                            </div>
                        </Stack>
                    </div>
                </details>
            ))}
            <div>
                <Button
                    type="button"
                    variant="default"
                    onClick={() =>
                        onChange({
                            improvements: [
                                ...improvements,
                                {
                                    name: "",
                                    required: [],
                                    excluded: [],
                                    ranks: [],
                                    firstRequires: "",
                                    minimumStat: "",
                                    minimum: "0",
                                    modifiers: [],
                                },
                            ],
                        })
                    }
                >
                    Add improvement
                </Button>
            </div>
        </Stack>
    );
}

type Band = { kind: string; value: string; end: string };
type RollTable = {
    matchSlot?: string;
    matchWhen?: string;
    previous?: string;
    picklist?: string;
    dice: string;
    modifiers: { label: string; amount: string; source?: string }[];
    results: {
        gangEffect?: string;
        replacement?: string;
        statRolls?: { stat: string; values: string[] }[];
        name: string;
        bands: Band[];
        changes: Change[];
    }[];
};
const diceOptions = ["d3", "d6", "2d6"].map((value) => ({
    value,
    label: value.toUpperCase(),
}));
const emptyTable: RollTable = { dice: "d6", modifiers: [], results: [] };
function readTable(value: unknown): RollTable | undefined {
    const table = record(value);
    if (
        !table ||
        !Array.isArray(table.modifiers) ||
        !Array.isArray(table.results)
    )
        return undefined;
    return {
        dice: string(table.dice),
        previous: string(table.previous),
        picklist: string(table.picklist),
        matchSlot: string(table.matchSlot),
        matchWhen: string(table.matchWhen),
        modifiers: table.modifiers.map((m) => ({
            source: string(m?.source) || "manual",
            label: string(m?.label),
            amount: string(m?.amount),
        })),
        results: table.results.map((r) => ({
            gangEffect: string(r?.gangEffect),
            replacement: string(r?.replacement),
            statRolls: Array.isArray(r?.statRolls)
                ? r.statRolls.map(
                      (row: { stat: string; values: string[] }) => ({
                          stat: string(row?.stat),
                          values: Array.from({ length: 6 }, (_, i) =>
                              string(row?.values?.[i]),
                          ),
                      }),
                  )
                : [],
            name: string(r?.name),
            bands: Array.isArray(r?.bands)
                ? r.bands.map((b: Band) => ({
                      kind: string(b?.kind),
                      value: string(b?.value),
                      end: string(b?.end),
                  }))
                : [],
            changes: Array.isArray(r?.changes)
                ? r.changes.map(readChange).filter(Boolean)
                : [],
        })),
    };
}
function BoonEditor({
    value,
    types,
    index,
    edit,
}: {
    value: Outcome;
    types: Option[];
    index: number;
    edit: (patch: Partial<Outcome>) => void;
}) {
    const id = "boon-" + index;
    return (
        <Stack>
            <Field label="Asset type" htmlFor={id + "-type"}>
                <Select
                    id={id + "-type"}
                    labelText="Asset type"
                    options={types}
                    value={value.boonType || ""}
                    onChange={(boonType) => edit({ boonType })}
                />
            </Field>
            <Field label="Source" htmlFor={id + "-source"}>
                <Select
                    id={id + "-source"}
                    labelText="Source"
                    options={[
                        { value: "own", label: "Choose one held by your gang" },
                        {
                            value: "opponent",
                            label: "Draw one at random from an opponent this cycle",
                        },
                    ]}
                    value={value.boonSource || ""}
                    onChange={(boonSource) => edit({ boonSource })}
                />
            </Field>
            <Text variant="supporting">
                {value.boonSource === "opponent"
                    ? "Pay the asset’s income, including campaign overrides. The other gang keeps its assets and choices."
                    : "Repeat the current boon without changing the holding."}{" "}
                Resolve non-credit rewards manually.
            </Text>
            <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Roll to collect" htmlFor={id + "-die"}>
                    <Select
                        id={id + "-die"}
                        labelText="Roll to collect"
                        placeholder="Always collect"
                        options={diceOptions}
                        value={value.boonDice || ""}
                        onChange={(boonDice) =>
                            edit({ boonDice, threshold: "" })
                        }
                    />
                </Field>
                {value.boonDice && (
                    <Field label="Minimum roll" htmlFor={id + "-min"}>
                        <Input
                            type="number"
                            id={id + "-min"}
                            value={value.threshold || ""}
                            onChange={(event) =>
                                edit({ threshold: event.target.value })
                            }
                        />
                    </Field>
                )}
            </div>
        </Stack>
    );
}

function RollEditor({
    table = emptyTable,
    options,
    picklists,
    actions,
    save,
    counters,
    number,
}: {
    table?: RollTable;
    options: ActionBuilderProps;
    picklists: Option[];
    actions: Option[];
    save: (value: RollTable) => void;
    counters: Option[];
    number: number;
}) {
    const prefix = useId();
    const { results, modifiers } = table;
    const addBand = (first: boolean) => ({
        kind: first ? "below" : "above",
        value: first ? "3" : "4",
        end: "",
    });
    return (
        <Stack>
            <Field label="Dice" htmlFor={`${prefix}-dice`}>
                <Select
                    id={`${prefix}-dice`}
                    labelText="Dice"
                    value={table.dice}
                    options={diceOptions}
                    onChange={(dice) => save({ ...table, dice })}
                />
            </Field>
            <Field label="Gang choice" htmlFor={prefix + "-picklist"}>
                <Select
                    id={prefix + "-picklist"}
                    labelText="Gang choice"
                    placeholder="No gang choice"
                    options={picklists}
                    value={table.picklist || ""}
                    onChange={(picklist) =>
                        save({
                            ...table,
                            picklist,
                            ...(!picklist
                                ? { matchSlot: "", matchWhen: "" }
                                : {}),
                        })
                    }
                />
            </Field>
            {table.picklist && (
                <Field
                    label="Remind the player to match"
                    htmlFor={prefix + "-match"}
                >
                    <Select
                        id={prefix + "-match"}
                        labelText="Remind the player to match"
                        value={table.matchSlot || ""}
                        placeholder="No reminder"
                        options={options.slotTypes}
                        onChange={(matchSlot) =>
                            save({
                                ...table,
                                matchSlot,
                                matchWhen: matchSlot ? table.matchWhen : "",
                            })
                        }
                    />
                </Field>
            )}
            {table.picklist && table.matchSlot && (
                <Field
                    label="Show reminder when the gang has"
                    htmlFor={prefix + "-when"}
                >
                    <Select
                        id={prefix + "-when"}
                        labelText="Show reminder when the gang has"
                        value={table.matchWhen || ""}
                        placeholder="Always show"
                        options={options.gangPicks || []}
                        onChange={(matchWhen) => save({ ...table, matchWhen })}
                    />
                </Field>
            )}
            <Field label="Previous action" htmlFor={prefix + "-previous"}>
                <Select
                    id={prefix + "-previous"}
                    labelText="Previous action"
                    placeholder="No previous participant"
                    options={actions}
                    value={table.previous || ""}
                    onChange={(previous) => save({ ...table, previous })}
                />
            </Field>
            {!table.previous &&
                results.some((r) =>
                    r.changes.some((c) => c.recipient === "participant"),
                ) && (
                    <Text variant="supporting">
                        Choose a previous action or change the reward recipient.
                    </Text>
                )}
            {!table.picklist &&
                (modifiers.some((m) => m.source && m.source !== "manual") ||
                    results.some((r) => r.gangEffect)) && (
                    <Text variant="supporting">
                        Choose a gang picklist or remove the comparisons and
                        selection changes.
                    </Text>
                )}
            {table.previous && (
                <Text variant="supporting">
                    Another fighter who completed this action in the same cycle
                    can receive a reward. If nobody qualifies, skip their
                    changes.
                </Text>
            )}
            <SectionHeading level={4} variant="emphasis">
                Roll modifiers
            </SectionHeading>
            <Text variant="supporting">
                {table.picklist
                    ? "Compare the chosen option with the gang’s current selection or ask the player. Neither comparison applies without a current selection."
                    : "Players tick the conditions that apply before rolling."}
            </Text>
            {modifiers.map((m, i) => {
                const edit = (patch: Partial<typeof m>) =>
                    save({
                        ...table,
                        modifiers: modifiers.map((v, j) =>
                            i === j ? { ...v, ...patch } : v,
                        ),
                    });
                return (
                    <div
                        key={i}
                        className="grid grid-cols-[minmax(0,1fr)_5rem_auto] items-end gap-2"
                    >
                        {(table.picklist ||
                            (m.source && m.source !== "manual")) && (
                            <div className="col-span-full">
                                <Select
                                    labelText="When to apply"
                                    options={[
                                        {
                                            label: "Player confirms",
                                            value: "manual",
                                        },
                                        {
                                            label: "Matches current selection",
                                            value: "same",
                                        },
                                        {
                                            label: "Differs from current selection",
                                            value: "different",
                                        },
                                    ]}
                                    value={m.source || "manual"}
                                    onChange={(source) => edit({ source })}
                                />
                            </div>
                        )}
                        <Field
                            label="Condition"
                            htmlFor={`${prefix}-condition-${i}`}
                        >
                            <Input
                                id={`${prefix}-condition-${i}`}
                                aria-label="Condition"
                                value={m.label}
                                maxLength={200}
                                onChange={(e) =>
                                    edit({ label: e.target.value })
                                }
                            />
                        </Field>
                        <Field
                            label="Modifier"
                            htmlFor={`${prefix}-modifier-${i}`}
                        >
                            <Input
                                id={`${prefix}-modifier-${i}`}
                                aria-label="Modifier"
                                type="number"
                                value={m.amount}
                                onChange={(e) =>
                                    edit({ amount: e.target.value })
                                }
                            />
                        </Field>
                        <Button
                            variant="ghost"
                            aria-label="Remove modifier"
                            onClick={() =>
                                save({
                                    ...table,
                                    modifiers: modifiers.filter(
                                        (_, j) => i !== j,
                                    ),
                                })
                            }
                        >
                            <Icon name="trash-2" />
                        </Button>
                    </div>
                );
            })}
            <div>
                <Button
                    variant="ghost"
                    onClick={() =>
                        save({
                            ...table,
                            modifiers: [
                                ...modifiers,
                                { label: "", amount: "1" },
                            ],
                        })
                    }
                >
                    Add modifier
                </Button>
            </div>
            <SectionHeading level={4} variant="emphasis">
                Results
            </SectionHeading>
            <Text variant="supporting">
                Natural totals take priority. Cover every modified total once,
                from “At most” to “At least”.
            </Text>
            {results.map((r, i) => {
                const shape = options.profiles?.find(
                    (p) => p.value === r.replacement,
                )?.shape;
                const stats = shape
                    ? options.profileStats?.[shape] || []
                    : undefined;
                const edit = (patch: Partial<typeof r>) =>
                    save({
                        ...table,
                        results: results.map((v, j) =>
                            i === j ? { ...v, ...patch } : v,
                        ),
                    });
                return (
                    <div
                        key={i}
                        className="rounded-box border border-box-border p-3"
                    >
                        <Stack>
                            <Field
                                label={"Result " + (i + 1)}
                                htmlFor={`${prefix}-result-${i}`}
                            >
                                <Input
                                    id={`${prefix}-result-${i}`}
                                    aria-label={"Result " + (i + 1)}
                                    value={r.name}
                                    maxLength={200}
                                    onChange={(e) =>
                                        edit({ name: e.target.value })
                                    }
                                />
                            </Field>
                            {r.bands.map((b, j) => {
                                const update = (p: Partial<Band>) =>
                                    edit({
                                        bands: r.bands.map((item, k) =>
                                            j === k ? { ...item, ...p } : item,
                                        ),
                                    });
                                return (
                                    <div
                                        key={j}
                                        className="flex items-center gap-2"
                                    >
                                        <Select
                                            labelText="Roll condition"
                                            value={b.kind}
                                            options={[
                                                {
                                                    value: "below",
                                                    label: "At most",
                                                },
                                                {
                                                    value: "above",
                                                    label: "At least",
                                                },
                                                {
                                                    value: "between",
                                                    label: "Between",
                                                },
                                                {
                                                    value: "exact",
                                                    label: "Exactly",
                                                },
                                                {
                                                    value: "natural",
                                                    label: "Natural",
                                                },
                                            ]}
                                            onChange={(kind) =>
                                                update({ kind })
                                            }
                                        />
                                        <Input
                                            aria-label="Roll total"
                                            type="number"
                                            value={b.value}
                                            onChange={(e) =>
                                                update({
                                                    value: e.target.value,
                                                })
                                            }
                                        />
                                        {b.kind === "between" && (
                                            <Input
                                                aria-label="Through"
                                                type="number"
                                                value={b.end}
                                                onChange={(e) =>
                                                    update({
                                                        end: e.target.value,
                                                    })
                                                }
                                            />
                                        )}
                                        {r.bands.length > 1 && (
                                            <Button
                                                variant="ghost"
                                                aria-label="Remove condition"
                                                onClick={() =>
                                                    edit({
                                                        bands: r.bands.filter(
                                                            (_, k) => k !== j,
                                                        ),
                                                    })
                                                }
                                            >
                                                <Icon name="trash-2" />
                                            </Button>
                                        )}
                                    </div>
                                );
                            })}
                            <div>
                                <Button
                                    variant="ghost"
                                    onClick={() =>
                                        edit({
                                            bands: [
                                                ...r.bands,
                                                {
                                                    kind: "natural",
                                                    value: "",
                                                    end: "",
                                                },
                                            ],
                                        })
                                    }
                                >
                                    Add another condition
                                </Button>
                            </div>
                            <SectionHeading level={4} variant="emphasis">
                                Changes
                            </SectionHeading>
                            {(table.picklist || r.gangEffect) && (
                                <Field
                                    label="Gang selection"
                                    htmlFor={prefix + "-effect-" + i}
                                >
                                    <Select
                                        id={prefix + "-effect-" + i}
                                        labelText="Gang selection"
                                        placeholder="Keep current selection"
                                        value={r.gangEffect || ""}
                                        options={[
                                            {
                                                value: "set",
                                                label: "Set to chosen option",
                                            },
                                            {
                                                value: "clear",
                                                label: "Clear current selection",
                                            },
                                        ]}
                                        onChange={(gangEffect) =>
                                            edit({ gangEffect })
                                        }
                                    />
                                </Field>
                            )}
                            {(table.previous || r.replacement) && (
                                <Field
                                    label="Previous participant"
                                    htmlFor={prefix + "-replace-" + i}
                                >
                                    <Select
                                        id={prefix + "-replace-" + i}
                                        labelText="Previous participant"
                                        value={r.replacement || ""}
                                        placeholder="Keep on the roster"
                                        options={(options.profiles || []).map(
                                            (p) => ({
                                                ...p,
                                                label:
                                                    "Replace with " + p.label,
                                            }),
                                        )}
                                        onChange={(replacement) =>
                                            edit({ replacement, statRolls: [] })
                                        }
                                    />
                                </Field>
                            )}
                            {r.replacement && (
                                <Stack>
                                    <Text variant="supporting">
                                        Move paid kit to the stash and remove
                                        the participant without a refund. Add a
                                        new model for free at its normal rating.
                                    </Text>
                                    <SectionHeading
                                        level={5}
                                        variant="emphasis"
                                    >
                                        Roll characteristics
                                    </SectionHeading>
                                    <Text variant="supporting">
                                        Roll a separate D6 for each
                                        characteristic you add. Enter its value
                                        for each face.
                                    </Text>
                                    {(r.statRolls || []).map((row, index) => (
                                        <Stack spacing="tight" key={index}>
                                            <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2">
                                                <Select
                                                    labelText={
                                                        "Characteristic " +
                                                        (index + 1)
                                                    }
                                                    options={(
                                                        options.stats || []
                                                    ).filter(
                                                        (s) =>
                                                            !stats ||
                                                            stats.includes(
                                                                s.value,
                                                            ),
                                                    )}
                                                    value={row.stat}
                                                    onChange={(stat) =>
                                                        edit({
                                                            statRolls:
                                                                r.statRolls?.map(
                                                                    (v, k) =>
                                                                        k ===
                                                                        index
                                                                            ? {
                                                                                  ...v,
                                                                                  stat,
                                                                              }
                                                                            : v,
                                                                ),
                                                        })
                                                    }
                                                />
                                                <Button
                                                    variant="ghost"
                                                    aria-label={
                                                        "Remove characteristic " +
                                                        (index + 1)
                                                    }
                                                    onClick={() =>
                                                        edit({
                                                            statRolls:
                                                                r.statRolls?.filter(
                                                                    (_, k) =>
                                                                        k !==
                                                                        index,
                                                                ),
                                                        })
                                                    }
                                                >
                                                    <Icon name="trash-2" />
                                                </Button>
                                            </div>
                                            <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                                                {row.values.map(
                                                    (value, face) => {
                                                        const id =
                                                            prefix +
                                                            "-value-" +
                                                            i +
                                                            "-" +
                                                            index +
                                                            "-" +
                                                            face;
                                                        return (
                                                            <Field
                                                                key={face}
                                                                label={
                                                                    "On " +
                                                                    (face + 1)
                                                                }
                                                                htmlFor={id}
                                                            >
                                                                <Input
                                                                    id={id}
                                                                    value={
                                                                        value
                                                                    }
                                                                    maxLength={
                                                                        10
                                                                    }
                                                                    onChange={(
                                                                        e,
                                                                    ) =>
                                                                        edit({
                                                                            statRolls:
                                                                                r.statRolls?.map(
                                                                                    (
                                                                                        v,
                                                                                        k,
                                                                                    ) =>
                                                                                        k ===
                                                                                        index
                                                                                            ? {
                                                                                                  ...v,
                                                                                                  values: v.values.map(
                                                                                                      (
                                                                                                          x,
                                                                                                          n,
                                                                                                      ) =>
                                                                                                          face ===
                                                                                                          n
                                                                                                              ? e
                                                                                                                    .target
                                                                                                                    .value
                                                                                                              : x,
                                                                                                  ),
                                                                                              }
                                                                                            : v,
                                                                                ),
                                                                        })
                                                                    }
                                                                />
                                                            </Field>
                                                        );
                                                    },
                                                )}
                                            </div>
                                        </Stack>
                                    ))}
                                    <div>
                                        <Button
                                            variant="ghost"
                                            onClick={() =>
                                                edit({
                                                    statRolls: [
                                                        ...(r.statRolls || []),
                                                        {
                                                            stat: "",
                                                            values: Array(
                                                                6,
                                                            ).fill(""),
                                                        },
                                                    ],
                                                })
                                            }
                                        >
                                            Add characteristic
                                        </Button>
                                    </div>
                                </Stack>
                            )}
                            {!r.replacement &&
                                !r.gangEffect &&
                                !r.changes.length && (
                                    <Text variant="supporting">
                                        No changes for this result.
                                    </Text>
                                )}
                            <ol className="grid gap-2">
                                {r.changes.map((change, j) => (
                                    <OutcomeChange
                                        key={j}
                                        rolled
                                        participant={
                                            !!table.previous ||
                                            change.recipient === "participant"
                                        }
                                        onMoveUp={
                                            j === 0
                                                ? undefined
                                                : () => {
                                                      const changes = [
                                                          ...r.changes,
                                                      ];
                                                      [
                                                          changes[j - 1],
                                                          changes[j],
                                                      ] = [
                                                          changes[j],
                                                          changes[j - 1],
                                                      ];
                                                      edit({ changes });
                                                  }
                                        }
                                        change={change}
                                        outcomeNumber={number}
                                        number={j + 1}
                                        counters={counters}
                                        slotTypes={[]}
                                        onChange={(p) =>
                                            edit({
                                                changes: r.changes.map(
                                                    (item, k) =>
                                                        j === k
                                                            ? { ...item, ...p }
                                                            : item,
                                                ),
                                            })
                                        }
                                        onRemove={() =>
                                            edit({
                                                changes: r.changes.filter(
                                                    (_, k) => k !== j,
                                                ),
                                            })
                                        }
                                    />
                                ))}
                            </ol>
                            <InlineGroup>
                                <Button
                                    variant="ghost"
                                    onClick={() =>
                                        edit({
                                            changes: [
                                                ...r.changes,
                                                {
                                                    kind: "credits",
                                                    mode: "add",
                                                    amount: "1",
                                                    counter: "",
                                                    slotType: "",
                                                },
                                            ],
                                        })
                                    }
                                >
                                    Add change
                                </Button>
                                <Button
                                    variant="ghost"
                                    onClick={() =>
                                        save({
                                            ...table,
                                            results: results.filter(
                                                (_, j) => i !== j,
                                            ),
                                        })
                                    }
                                >
                                    Remove result
                                </Button>
                            </InlineGroup>
                        </Stack>
                    </div>
                );
            })}
            <div>
                <Button
                    variant="ghost"
                    onClick={() =>
                        save({
                            ...table,
                            results: [
                                ...results,
                                {
                                    name: "",
                                    bands: [addBand(!results.length)],
                                    changes: [],
                                },
                            ],
                        })
                    }
                >
                    Add result
                </Button>
            </div>
        </Stack>
    );
}
function OutcomeChange({
    onMoveUp,
    rolled = false,
    participant,
    change,
    outcomeNumber,
    number,
    counters,
    slotTypes,
    onChange,
    onRemove,
}: {
    onMoveUp?: () => void;
    participant?: boolean;
    rolled?: boolean;
    change: Change;
    outcomeNumber: number;
    number: number;
    counters: Option[];
    slotTypes: Option[];
    onChange: (fields: Partial<Change>) => void;
    onRemove: () => void;
}) {
    const label = `Outcome ${outcomeNumber} change ${number}`;
    const amountId = useId();
    const amount = (
        <Input
            id={amountId}
            aria-label={`${label} amount`}
            type="number"
            min={change.kind === "counter" || change.dice ? 0 : 1}
            value={change.amount}
            onChange={(event) => onChange({ amount: event.target.value })}
        />
    );
    return (
        <li className="rounded-box border border-box-border p-3">
            <div className="flex items-start gap-2">
                <div
                    className={
                        rolled
                            ? "grid min-w-0 flex-1 items-end gap-2 sm:grid-cols-3"
                            : "grid min-w-0 flex-1 gap-2 sm:grid-cols-2"
                    }
                >
                    <Select
                        labelText={`${label} type`}
                        value={change.kind}
                        options={[
                            { value: "counter", label: "Change counter" },
                            { value: "picks", label: "Remove picks" },
                            { value: "credits", label: "Give gang credits" },
                            {
                                value: "trade_points",
                                label: "Add Trade Points to visit",
                            },
                            {
                                value: "trade_points_from_counter",
                                label: "Add Trade Points from counter",
                            },
                        ].filter(
                            (option) =>
                                !rolled ||
                                ["credits", "counter"].includes(option.value),
                        )}
                        onChange={(value) =>
                            onChange({
                                kind: value as Change["kind"],
                                recipient: "actor",
                            })
                        }
                    />
                    {participant && change.kind === "counter" && (
                        <Select
                            labelText="Reward recipient"
                            value={change.recipient || "actor"}
                            options={[
                                { value: "actor", label: "Acting fighter" },
                                {
                                    value: "participant",
                                    label: "Previous participant",
                                },
                            ]}
                            onChange={(recipient) => onChange({ recipient })}
                        />
                    )}
                    {rolled && (
                        <Select
                            labelText="Reward dice"
                            placeholder="Fixed amount"
                            value={change.dice || ""}
                            options={diceOptions}
                            onChange={(dice) => onChange({ dice })}
                        />
                    )}
                    {change.kind === "counter" && (
                        <>
                            <Select
                                labelText={`${label} counter`}
                                value={change.counter}
                                options={counters}
                                onChange={(counter) => onChange({ counter })}
                            />
                            <Select
                                labelText={`${label} mode`}
                                value={change.mode}
                                options={[
                                    { value: "set", label: "Set to" },
                                    { value: "add", label: "Add" },
                                    { value: "subtract", label: "Subtract" },
                                ]}
                                onChange={(value) =>
                                    onChange({ mode: value as Change["mode"] })
                                }
                            />
                        </>
                    )}
                    {change.kind === "trade_points_from_counter" ? (
                        <Select
                            labelText={`${label} contribution counter`}
                            placeholder="Choose a contribution counter"
                            value={change.counter}
                            options={counters}
                            onChange={(counter) => onChange({ counter })}
                        />
                    ) : change.kind === "picks" ? (
                        <Select
                            labelText={`${label} slot type`}
                            value={change.slotType}
                            options={slotTypes}
                            onChange={(slotType) => onChange({ slotType })}
                        />
                    ) : rolled ? (
                        <Field
                            label={change.dice ? "Add to roll" : "Amount"}
                            htmlFor={amountId}
                        >
                            {amount}
                        </Field>
                    ) : (
                        amount
                    )}
                </div>
                {onMoveUp && (
                    <Button
                        variant="ghost"
                        aria-label={`Move change ${number} up`}
                        onClick={onMoveUp}
                    >
                        ↑
                    </Button>
                )}
                <Button
                    variant="ghost"
                    className="shrink-0"
                    aria-label={`Remove change ${number}`}
                    title={`Remove change ${number}`}
                    onClick={onRemove}
                >
                    <Icon name="trash-2" />
                </Button>
            </div>
        </li>
    );
}

function defaultDraft(props: ActionBuilderProps): Draft {
    return {
        name: "",
        timing: "post_cycle",
        requiresEndedCycle: false,
        warnSelectedFighterAction: false,
        cycleFighterLimit: "",
        acquisitionPrice: "0",
        useMode: "paid",
        minimumXp: "5",
        prices: [
            { resource: "credits", payer: "gang", counter: "", amount: "" },
        ],
        rankCounter: props.counters[0]?.value || "",
        rankTable: "",
        outcomes: [],
    };
}

function record(value: unknown): Record<string, unknown> | null {
    return value !== null && typeof value === "object" && !Array.isArray(value)
        ? (value as Record<string, unknown>)
        : null;
}

function string(value: unknown, fallback = ""): string {
    return typeof value === "string" ? value : fallback;
}

function readPrice(value: unknown): Price | null {
    const price = record(value);
    if (!price) return null;
    return {
        resource: price.resource === "counter" ? "counter" : "credits",
        payer: price.payer === "fighter" ? "fighter" : "gang",
        counter: string(price.counter),
        amount: string(price.amount),
    };
}

function readChange(value: unknown): Change | null {
    const change = record(value);
    if (!change) return null;
    return {
        kind:
            change.kind === "credits" ||
            change.kind === "picks" ||
            change.kind === "trade_points" ||
            change.kind === "trade_points_from_counter"
                ? change.kind
                : "counter",
        recipient: string(change.recipient) || "actor",
        dice: string(change.dice),
        counter: string(change.counter),
        mode:
            change.mode === "add" || change.mode === "subtract"
                ? change.mode
                : "set",
        amount: string(change.amount),
        slotType: string(change.slotType),
    };
}

function strings(value: unknown): string[] {
    return Array.isArray(value)
        ? value.filter((item): item is string => typeof item === "string")
        : [];
}

function readResult(value: unknown): CheckResult {
    const result = record(value) || {};
    return {
        profile: string(result.profile),
        effects: string(result.effects),
        clearType: string(result.clearType),
        status: string(result.status),
        stashEquipment: result.stashEquipment === true,
    };
}

function FighterResultFields({
    label,
    value,
    props,
    change,
}: {
    label: string;
    value: CheckResult;
    props: ActionBuilderProps;
    change: (value: CheckResult) => void;
}) {
    const id = useId();
    const fields: [
        keyof Omit<CheckResult, "stashEquipment">,
        string,
        Option[] | undefined,
    ][] = [
        ["profile", "Convert to profile", props.profiles],
        ["effects", "Apply effect bundle", props.effectBundles],
        ["clearType", "Clear lasting effects", props.effectTypes],
        ["status", "Set status", props.statuses],
    ];
    return (
        <fieldset className={panel}>
            <legend>{label}</legend>
            <Stack>
                {fields.map(([key, title, options]) => (
                    <Field key={key} label={title} htmlFor={id + key}>
                        <Select
                            id={id + key}
                            labelText={title}
                            placeholder="No change"
                            value={value[key] || ""}
                            options={options || []}
                            onChange={(next) =>
                                change({ ...value, [key]: next })
                            }
                        />
                    </Field>
                ))}
                <Field
                    variant="toggle"
                    htmlFor={id + "kit"}
                    label="Move equipment to the gang stash"
                >
                    <Checkbox
                        id={id + "kit"}
                        checked={!!value.stashEquipment}
                        onChange={(e) =>
                            change({
                                ...value,
                                stashEquipment: e.target.checked,
                            })
                        }
                    />
                </Field>
            </Stack>
        </fieldset>
    );
}

function FighterResultOptions({
    value,
    props,
    change,
}: {
    value: Outcome;
    props: ActionBuilderProps;
    change: (patch: Partial<Outcome>) => void;
}) {
    const id = useId();
    const selectors: [
        "excludedProfiles" | "cycleInjuries" | "conflictingActions",
        string,
        Option[] | undefined,
    ][] = [
        ["excludedProfiles", "Exclude these profiles", props.profiles],
        [
            "cycleInjuries",
            "Injury results that allow critical or dead fighters this cycle",
            props.injuryResults,
        ],
        [
            "conflictingActions",
            "Warn about other actions on this fighter",
            props.postCycleActions,
        ],
    ];
    return (
        <>
            {selectors.map(([key, label, options]) => (
                <Field key={key} htmlFor={id + key} label={label}>
                    <NativeSelect
                        id={id + key}
                        multiple
                        value={value[key] || []}
                        onChange={(e) =>
                            change({
                                [key]: Array.from(
                                    e.target.selectedOptions,
                                    (option) => option.value,
                                ),
                            })
                        }
                    >
                        {options?.map((option) => (
                            <option key={option.value} value={option.value}>
                                {option.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            ))}
            <FighterResultFields
                label="On a pass"
                value={value.onPass || {}}
                props={props}
                change={(onPass) => change({ onPass })}
            />
            <FighterResultFields
                label="On a failure"
                value={value.onFail || {}}
                props={props}
                change={(onFail) => change({ onFail })}
            />
        </>
    );
}

export function readOutcome(value: unknown): Outcome | null {
    const outcome = record(value);
    if (!outcome) return null;
    return {
        table: readTable(outcome.table),
        existing: string(outcome.existing),
        name: string(outcome.name),
        eligibilityCounter: string(outcome.eligibilityCounter),
        additionalUse: outcome.additionalUse === true,
        hostCategory: string(outcome.hostCategory),
        fittingCategory: string(outcome.fittingCategory),
        purchaseCollection: string(outcome.purchaseCollection),
        fittingLimit: string(outcome.fittingLimit),
        operation:
            outcome.operation === "change_fittings" ||
            outcome.operation === "improve_weapon" ||
            outcome.operation === "modify_weapon_profile" ||
            outcome.operation === "treat_model" ||
            outcome.operation === "model_check" ||
            outcome.operation === "roll_for_result" ||
            outcome.operation === "collect_boon" ||
            outcome.operation === "record_action" ||
            outcome.operation === "generate_tactic" ||
            outcome.operation === "remove_effects" ||
            outcome.operation === "advancement" ||
            outcome.operation === "changes"
                ? outcome.operation
                : "augment",
        fighterDetails: Array.isArray(outcome.fighterDetails)
            ? outcome.fighterDetails.filter(
                  (v): v is string => typeof v === "string",
              )
            : undefined,
        includeStash: outcome.includeStash !== false,
        ratingGain: string(outcome.ratingGain) || "0",
        weaponGroups: Array.isArray(outcome.weaponGroups)
            ? outcome.weaponGroups.filter(
                  (x) =>
                      record(x) &&
                      typeof x.category === "string" &&
                      typeof x.trait === "string",
              )
            : [],
        improvements: Array.isArray(outcome.improvements)
            ? outcome.improvements.filter(
                  (x) =>
                      record(x) &&
                      typeof x.name === "string" &&
                      [x.required, x.excluded, x.ranks, x.modifiers].every(
                          Array.isArray,
                      ),
              )
            : [],
        weaponSection: string(outcome.weaponSection),
        bearerType: string(outcome.bearerType),
        excludedTrait: string(outcome.excludedTrait),
        duration: string(outcome.duration) || "next_cycle",
        weaponModifiers: Array.isArray(outcome.weaponModifiers)
            ? outcome.weaponModifiers.flatMap((raw) => {
                  const row = record(raw);
                  return row
                      ? [
                            {
                                name: string(row.name),
                                existing: string(row.existing),
                                kind: string(row.kind),
                                target: string(row.target),
                                amount: string(row.amount),
                                mode: string(row.mode),
                            },
                        ]
                      : [];
              })
            : [],
        unitPrice: string(outcome.unitPrice),
        boonSource: string(outcome.boonSource),
        boonType: string(outcome.boonType),
        boonDice: string(outcome.boonDice),
        guidance: string(outcome.guidance),
        clearCritical: outcome.clearCritical === true,
        medicalCare: string(outcome.medicalCare),
        threshold: string(outcome.threshold),
        targetProfiles: Array.isArray(outcome.targetProfiles)
            ? outcome.targetProfiles.filter(
                  (v): v is string => typeof v === "string",
              )
            : [],
        restrictProfiles: outcome.restrictProfiles === true,
        recoverCritical: outcome.recoverCritical === true,
        checkMode: string(outcome.checkMode) || "counter",
        onPass: readResult(outcome.onPass),
        onFail: readResult(outcome.onFail),
        excludedProfiles: strings(outcome.excludedProfiles),
        cycleInjuries: strings(outcome.cycleInjuries),
        conflictingActions: strings(outcome.conflictingActions),
        checkStat: string(outcome.checkStat),
        checkCounter: string(outcome.checkCounter),
        passAmount: string(outcome.passAmount),
        failAmount: string(outcome.failAmount),
        targetSubtypes: Array.isArray(outcome.targetSubtypes)
            ? outcome.targetSubtypes.filter(
                  (item): item is string => typeof item === "string",
              )
            : [],
        excludeRecovery: outcome.excludeRecovery === true,
        otherModelType: string(outcome.otherModelType),
        discountCounter: string(outcome.discountCounter),
        excludeCritical: outcome.excludeCritical === true,
        slotType: string(outcome.slotType),
        slot: string(outcome.slot),
        changes: Array.isArray(outcome.changes)
            ? outcome.changes
                  .map(readChange)
                  .filter((change) => change !== null)
            : [],
    };
}

function readDraft(props: ActionBuilderProps): Draft {
    const defaults = defaultDraft(props);
    if (!props.draft) return defaults;
    try {
        const draft = record(JSON.parse(props.draft));
        if (!draft) return defaults;
        return {
            name: string(draft.name),
            timing:
                draft.timing === "recruitment" ? "recruitment" : "post_cycle",
            requiresEndedCycle: draft.requiresEndedCycle === true,
            warnSelectedFighterAction:
                draft.warnSelectedFighterAction === true ||
                (draft.warnSelectedFighterAction === undefined &&
                    Array.isArray(draft.outcomes) &&
                    draft.outcomes.some(
                        (outcome) =>
                            record(outcome)?.warnPatientAction === true,
                    )),
            cycleFighterLimit: string(draft.cycleFighterLimit),
            acquisitionPrice: string(draft.acquisitionPrice, "0"),
            useMode:
                draft.useMode === "recruitment" ||
                draft.useMode === "rank" ||
                draft.useMode === "battle" ||
                draft.useMode === "free"
                    ? draft.useMode
                    : "paid",
            prices: Array.isArray(draft.prices)
                ? draft.prices.map(readPrice).filter((price) => price !== null)
                : defaults.prices,
            minimumXp: string(draft.minimumXp, defaults.minimumXp),
            rankCounter: string(draft.rankCounter, defaults.rankCounter),
            rankTable: string(draft.rankTable),
            outcomes: Array.isArray(draft.outcomes)
                ? draft.outcomes
                      .map(readOutcome)
                      .filter((outcome) => outcome !== null)
                : [],
        };
    } catch {
        return defaults;
    }
}

function priceText(draft: Draft, props: ActionBuilderProps): string {
    if (draft.useMode === "recruitment") return "One use at recruitment";
    if (draft.useMode === "rank") return "Uses earned from ranks";
    if (draft.useMode === "battle")
        return `One use for ${draft.minimumXp}+ XP in one battle`;
    if (draft.useMode === "free") return "No use price";
    if (
        !draft.prices.length ||
        draft.prices.some((price) => !price.amount || Number(price.amount) < 1)
    )
        return "";
    return draft.prices
        .map((price) =>
            price.resource === "credits"
                ? `${price.amount}¢`
                : `${price.amount} ${props.counters.find((counter) => counter.value === price.counter)?.label || "counter"}`,
        )
        .join(" + ");
}

function outcomeDetail(outcome: Outcome, props: ActionBuilderProps): string {
    if (outcome.existing)
        return (
            props.outcomes.find((item) => item.value === outcome.existing)
                ?.detail || "Existing outcome"
        );
    if (outcome.operation === "treat_model")
        return "Treat a fighter’s lasting effects and put them into Recovery.";
    if (outcome.operation === "change_fittings")
        return "Change fitted equipment";
    if (outcome.operation === "improve_weapon")
        return "Improve every profile on one owned weapon";
    if (outcome.operation === "modify_weapon_profile")
        return `Modify one equipped weapon profile · ${outcome.duration === "permanent" ? "Permanent" : "End of next cycle"}`;
    if (outcome.operation === "model_check" && outcome.checkMode === "fighter")
        return "Roll 2D6 against the acting fighter’s characteristic and apply the matching changes to the selected fighter.";
    if (outcome.operation === "model_check")
        return "Roll 2D6 against the acting fighter’s characteristic and change the selected fighter’s counter.";
    if (outcome.operation === "roll_for_result")
        return (
            "Roll " +
            (outcome.table?.dice || "d6").toUpperCase() +
            " · " +
            (outcome.table?.results.map((r) => r.name).join(", ") ||
                "Add results")
        );
    if (outcome.operation === "collect_boon") {
        const kind =
            props.boonTypes?.find((t) => t.value === outcome.boonType)?.label ||
            "asset";
        const target =
            outcome.boonSource === "opponent"
                ? "Draw from an opponent"
                : "Choose from your gang";
        return (
            target +
            ": " +
            kind +
            (outcome.boonDice
                ? " on " +
                  outcome.threshold +
                  "+ (" +
                  outcome.boonDice.toUpperCase() +
                  ")"
                : "")
        );
    }
    if (outcome.operation === "record_action")
        return outcome.guidance || "Record action only";
    if (outcome.operation === "generate_tactic")
        return "Generate one Gang Tactic from the gang’s tables";
    if (outcome.operation === "remove_effects")
        return `Remove selected ${props.effectTypes?.find((item) => item.value === outcome.slotType)?.label || "effects"} for ${outcome.unitPrice || "0"}¢ each`;
    if (outcome.operation === "augment")
        return `Advance a carried item in ${props.slotTypes.find((item) => item.value === outcome.slotType)?.label || "the selected tier ladder"}`;
    if (outcome.operation === "advancement")
        return `Resolve the ${props.slots.find((item) => item.value === outcome.slot)?.label || "selected"} slot`;
    const changes = outcome.changes.map((change) => {
        if (change.kind === "trade_points")
            return `Add ${change.amount || "?"} TP to the visit`;
        if (change.kind === "trade_points_from_counter") {
            const name = props.counters.find(
                (item) => item.value === change.counter,
            )?.label;
            return `Add Trade Points from ${name || "the selected counter"}`;
        }
        return change.kind === "credits"
            ? `Give the gang ${change.amount || "?"}¢`
            : change.kind === "picks"
              ? `Remove picks from ${props.slotTypes.find((item) => item.value === change.slotType)?.label || "slot"}`
              : `${change.mode === "set" ? "Set" : change.mode === "add" ? "Add to" : "Subtract from"} ${props.counters.find((item) => item.value === change.counter)?.label || "counter"} ${change.mode === "set" ? "to" : "by"} ${change.amount || "?"}`;
    });
    return changes.join("; ");
}

function choosesFighter(outcome: Outcome) {
    return (
        !outcome.existing &&
        (outcome.operation === "model_check" ||
            outcome.operation === "treat_model" ||
            (outcome.operation === "remove_effects" &&
                !!outcome.otherModelType))
    );
}

function issues(draft: Draft): string[] {
    const found: string[] = [];
    if (!draft.name.trim()) found.push("Name the action.");
    for (const o of draft.outcomes) {
        if (o.existing || o.operation !== "collect_boon") continue;
        if (!draft.requiresEndedCycle)
            found.push("Use ended-cycle timing to collect boons.");
        if (!o.boonType || !o.boonSource)
            found.push("Choose an asset type and source.");
        if (o.boonDice && !o.threshold)
            found.push("Enter the minimum roll for a boon.");
    }
    if (draft.requiresEndedCycle && !["paid", "free"].includes(draft.useMode))
        found.push("Ended-cycle actions can be free or have a use price.");
    if (
        draft.cycleFighterLimit &&
        (!Number.isInteger(Number(draft.cycleFighterLimit)) ||
            Number(draft.cycleFighterLimit) < 0)
    )
        found.push("Enter a whole number of fighters.");
    if (draft.useMode === "recruitment" && draft.timing !== "recruitment")
        found.push("Recruitment uses need recruitment timing.");
    if (
        (draft.useMode === "rank" || draft.useMode === "battle") &&
        draft.timing !== "post_cycle"
    )
        found.push("Rank and battle XP uses need after-cycle timing.");
    if (!draft.outcomes.length) found.push("Add at least one outcome.");
    draft.outcomes.forEach((outcome, index) => {
        if (outcome.existing) return;
        if (choosesFighter(outcome) && outcome.fighterDetails?.includes(""))
            found.push(
                `Choose a counter for the fighter details in outcome ${index + 1}.`,
            );
        if (!outcome.name.trim()) found.push(`Name outcome ${index + 1}.`);
        if (
            outcome.operation === "remove_effects" &&
            (!outcome.slotType ||
                !outcome.unitPrice ||
                !Number.isInteger(Number(outcome.unitPrice)) ||
                Number(outcome.unitPrice) < 0)
        )
            found.push(
                `Choose the effect type and enter credits per effect for outcome ${index + 1}.`,
            );
        if (
            outcome.operation === "improve_weapon" &&
            (!outcome.weaponGroups?.length || !outcome.improvements?.length)
        )
            found.push("Add an eligible category and a weapon improvement.");
        if (
            outcome.operation === "change_fittings" &&
            outcome.hostCategory &&
            !outcome.fittingCategory
        )
            found.push("Choose a fitting category for this equipment.");
        if (
            outcome.operation === "change_fittings" &&
            outcome.fittingLimit &&
            (!Number.isInteger(Number(outcome.fittingLimit)) ||
                Number(outcome.fittingLimit) < 1)
        )
            found.push("Enter a positive fitting limit or leave it blank.");
        if (outcome.operation === "modify_weapon_profile") {
            if (
                !outcome.weaponSection ||
                !outcome.bearerType ||
                !outcome.weaponModifiers?.length ||
                outcome.weaponModifiers.some(
                    (row) => !row.existing && !row.target,
                )
            )
                found.push(
                    "Choose the weapon section, bearer type and modifiers.",
                );
            if (outcome.duration !== "permanent" && !draft.requiresEndedCycle)
                found.push(
                    "Start this action from an ended cycle to use this duration.",
                );
        }
        if (outcome.operation === "augment" && !outcome.slotType)
            found.push(`Choose a tier slot type for outcome ${index + 1}.`);
        if (outcome.operation === "advancement" && !outcome.slot)
            found.push(`Choose an advancement slot for outcome ${index + 1}.`);
        if (outcome.operation === "changes" && !outcome.changes.length)
            found.push(`Add a change to outcome ${index + 1}.`);
        if (outcome.operation === "changes")
            outcome.changes.forEach((change, at) => {
                if (
                    change.kind === "counter" &&
                    (!change.counter ||
                        !change.amount ||
                        !Number.isInteger(Number(change.amount)) ||
                        Number(change.amount) < 0)
                )
                    found.push(
                        `Set the counter and amount for change ${at + 1} in outcome ${index + 1}.`,
                    );
                if (
                    change.kind === "credits" &&
                    (!Number.isInteger(Number(change.amount)) ||
                        Number(change.amount) < 1)
                )
                    found.push(
                        `Enter at least one credit for change ${at + 1} in outcome ${index + 1}.`,
                    );
                if (
                    change.kind === "trade_points" ||
                    change.kind === "trade_points_from_counter"
                ) {
                    if (!draft.requiresEndedCycle)
                        found.push(
                            "Start this action from an ended cycle to contribute Trade Points.",
                        );
                    if (
                        change.kind === "trade_points" &&
                        (!Number.isInteger(Number(change.amount)) ||
                            Number(change.amount) < 1)
                    )
                        found.push("Enter at least one Trade Point.");
                    if (
                        change.kind === "trade_points_from_counter" &&
                        !change.counter
                    )
                        found.push("Choose a contribution counter.");
                }
                if (change.kind === "picks" && !change.slotType)
                    found.push(
                        `Choose a slot type for change ${at + 1} in outcome ${index + 1}.`,
                    );
            });
    });
    if (
        draft.useMode === "paid" &&
        (!draft.prices.length ||
            draft.prices.some(
                (price) =>
                    !price.amount ||
                    Number(price.amount) < 1 ||
                    (price.resource === "counter" && !price.counter),
            ))
    )
        found.push("Set every part of the use price, or choose no use price.");
    if (
        draft.useMode === "battle" &&
        (!/^\d+$/.test(draft.minimumXp) || Number(draft.minimumXp) < 1)
    )
        found.push("Enter a battle XP threshold of at least 1.");
    if (draft.useMode === "rank" && !draft.rankTable)
        found.push("Choose a rank table.");
    return found;
}

export function ActionBuilder(props: ActionBuilderProps) {
    const root = useRef<HTMLDivElement>(null);
    const [draft, setDraft] = useState<Draft>(() => readDraft(props));
    const canWarn =
        draft.requiresEndedCycle &&
        draft.outcomes.some((outcome) =>
            outcome.existing
                ? props.outcomes.some(
                      (row) =>
                          row.value === outcome.existing && row.choosesFighter,
                  )
                : choosesFighter(outcome),
        );
    const [step, setStep] = useState(0);
    const [notice, setNotice] = useState("");
    const steps = ["Action", "Uses", "Outcomes", "Review"];
    const update = (change: Partial<Draft>) =>
        setDraft((old) => ({ ...old, ...change }));
    const editPrice = (at: number, change: Partial<Price>) =>
        update({
            prices: draft.prices.map((item, index) =>
                index === at ? { ...item, ...change } : item,
            ),
        });
    const editOutcome = (at: number, change: Partial<Outcome>) =>
        update({
            outcomes: draft.outcomes.map((item, index) =>
                index === at ? { ...item, ...change } : item,
            ),
        });
    const price = priceText(draft, props);
    const problems = issues(draft);
    const canSubmit = step === 3 && problems.length === 0;
    useEffect(() => {
        const form = root.current?.closest("form");
        if (!form) return;
        const refuseEarlySubmit = (event: SubmitEvent) => {
            if (!canSubmit) event.preventDefault();
        };
        form.addEventListener("submit", refuseEarlySubmit);
        return () => form.removeEventListener("submit", refuseEarlySubmit);
    }, [canSubmit]);
    const next = () => {
        if (step === 0 && !draft.name.trim()) {
            setNotice("Name the action before continuing.");
            return;
        }
        setNotice("");
        setStep(Math.min(step + 1, 3));
    };
    return (
        <div
            ref={root}
            className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_20rem]"
        >
            <div className="min-w-0">
                <nav
                    aria-label="Action setup steps"
                    className="mb-6 flex flex-wrap gap-2"
                >
                    {steps.map((name, index) => (
                        <button
                            key={name}
                            type="button"
                            onClick={() => setStep(index)}
                            aria-current={step === index ? "step" : undefined}
                            className={`rounded-full border px-4 py-2 text-sm font-medium ${step === index ? "border-accent text-ink-900 dark:text-ink-100" : "border-box-border text-muted"}`}
                        >
                            {index + 1}. {name}
                        </button>
                    ))}
                </nav>
                <div className={`${panel} space-y-6`}>
                    <div>
                        <Text variant="eyebrow">Step {step + 1} of 4</Text>
                        <SectionHeading
                            level={2}
                            variant="prominent"
                            className="mt-1"
                        >
                            {
                                [
                                    "Name and timing",
                                    "How uses work",
                                    "Outcomes",
                                    "Review action",
                                ][step]
                            }
                        </SectionHeading>
                    </div>
                    {step === 0 && (
                        <>
                            <Field label="Action name" htmlFor="action-name">
                                <Input
                                    id="action-name"
                                    value={draft.name}
                                    onChange={(event) =>
                                        update({ name: event.target.value })
                                    }
                                    placeholder="e.g. Suit Evolution"
                                />
                            </Field>
                            <fieldset className={field}>
                                <Text
                                    as="legend"
                                    variant="compact"
                                    className="block"
                                >
                                    When can it start?
                                </Text>
                                <div className="grid gap-3 sm:grid-cols-2">
                                    {(
                                        [
                                            [
                                                "recruitment",
                                                "At recruitment",
                                                "As the fighter is hired.",
                                            ],
                                            [
                                                "post_cycle",
                                                "Fighter edit page",
                                                "After-cycle actions available from the fighter’s page.",
                                            ],
                                            [
                                                "ended_cycle",
                                                "Post-cycle sequence",
                                                "After the campaign ends a cycle.",
                                            ],
                                        ] as const
                                    ).map(([value, title, description]) => (
                                        <label
                                            key={value}
                                            className={`flex cursor-pointer gap-3 rounded-box border p-4 ${(draft.requiresEndedCycle ? "ended_cycle" : draft.timing) === value ? "border-accent" : "border-box-border"}`}
                                        >
                                            <input
                                                type="radio"
                                                name="timing-ui"
                                                checked={
                                                    (draft.requiresEndedCycle
                                                        ? "ended_cycle"
                                                        : draft.timing) ===
                                                    value
                                                }
                                                onChange={() =>
                                                    update({
                                                        timing:
                                                            value ===
                                                            "ended_cycle"
                                                                ? "post_cycle"
                                                                : value,
                                                        requiresEndedCycle:
                                                            value ===
                                                            "ended_cycle",
                                                        ...(value !==
                                                        "ended_cycle"
                                                            ? {
                                                                  outcomes:
                                                                      draft.outcomes.map(
                                                                          (
                                                                              way,
                                                                          ) => ({
                                                                              ...way,
                                                                              eligibilityCounter:
                                                                                  "",
                                                                              additionalUse: false,
                                                                          }),
                                                                      ),
                                                              }
                                                            : {}),
                                                        cycleFighterLimit:
                                                            value ===
                                                            "ended_cycle"
                                                                ? draft.cycleFighterLimit
                                                                : "",
                                                        ...(value ===
                                                            "ended_cycle" &&
                                                        ![
                                                            "free",
                                                            "paid",
                                                        ].includes(
                                                            draft.useMode,
                                                        )
                                                            ? {
                                                                  useMode:
                                                                      "free" as const,
                                                              }
                                                            : {}),
                                                    })
                                                }
                                            />
                                            <span>
                                                <strong className="block">
                                                    {title}
                                                </strong>
                                                <Text
                                                    as="span"
                                                    variant="supporting"
                                                >
                                                    {description}
                                                </Text>
                                            </span>
                                        </label>
                                    ))}
                                </div>
                            </fieldset>
                            {draft.requiresEndedCycle && (
                                <Field
                                    label="Fighters per gang per cycle"
                                    htmlFor="cycle-fighter-limit"
                                >
                                    <Input
                                        id="cycle-fighter-limit"
                                        type="number"
                                        min="0"
                                        placeholder="No limit"
                                        value={draft.cycleFighterLimit}
                                        onChange={(event) =>
                                            update({
                                                cycleFighterLimit:
                                                    event.target.value,
                                            })
                                        }
                                    />
                                    <Text variant="supporting">
                                        Warn when another fighter would exceed
                                        this limit.
                                    </Text>
                                </Field>
                            )}
                            <details>
                                <Text
                                    as="summary"
                                    variant="small-label"
                                    className="cursor-pointer"
                                >
                                    Acquisition price
                                </Text>
                                <div className="mt-3 max-w-xs">
                                    <Field
                                        label="Price to acquire (¢)"
                                        htmlFor="acquisition-price"
                                    >
                                        <Input
                                            id="acquisition-price"
                                            type="number"
                                            min="0"
                                            value={draft.acquisitionPrice}
                                            onChange={(event) =>
                                                update({
                                                    acquisitionPrice:
                                                        event.target.value,
                                                })
                                            }
                                        />
                                        <Text
                                            variant="caption"
                                            className="mt-1"
                                        >
                                            This is separate from the price paid
                                            each time the action is used.
                                        </Text>
                                    </Field>
                                </div>
                            </details>
                        </>
                    )}
                    {step === 1 && (
                        <>
                            <Text variant="supporting">
                                Choose whether a fighter pays for each use or
                                earns a limited allowance.
                            </Text>
                            <div className="grid gap-3 sm:grid-cols-2">
                                {(
                                    [
                                        [
                                            "paid",
                                            "Pay each time",
                                            "Spend credits, a counter, or both.",
                                        ],
                                        [
                                            "recruitment",
                                            "Earn one use at recruitment",
                                            "One use when recruitment completes.",
                                        ],
                                        [
                                            "rank",
                                            "Earn uses from a rank table",
                                            "One use per threshold crossed.",
                                        ],
                                        [
                                            "battle",
                                            "Earn a use from battle XP",
                                            "One use for a qualifying XP award in one battle.",
                                        ],
                                        [
                                            "free",
                                            "No use price",
                                            "No payment or allowance.",
                                        ],
                                    ] as const
                                )
                                    .filter(
                                        ([value]) =>
                                            !draft.requiresEndedCycle ||
                                            value === "paid" ||
                                            value === "free",
                                    )
                                    .map(([value, title, description]) => (
                                        <label
                                            key={value}
                                            className={`flex cursor-pointer gap-3 rounded-box border p-4 ${draft.useMode === value ? "border-accent" : "border-box-border"}`}
                                        >
                                            <input
                                                type="radio"
                                                name="use-mode-ui"
                                                checked={
                                                    draft.useMode === value
                                                }
                                                onChange={() =>
                                                    update({
                                                        useMode: value,
                                                        timing:
                                                            value ===
                                                            "recruitment"
                                                                ? "recruitment"
                                                                : value ===
                                                                        "rank" ||
                                                                    value ===
                                                                        "battle"
                                                                  ? "post_cycle"
                                                                  : draft.timing,
                                                    })
                                                }
                                            />
                                            <span>
                                                <strong className="block">
                                                    {title}
                                                </strong>
                                                <Text
                                                    as="span"
                                                    variant="supporting"
                                                >
                                                    {description}
                                                </Text>
                                            </span>
                                        </label>
                                    ))}
                            </div>
                            {draft.useMode === "paid" && (
                                <section className="space-y-4 border-t border-box-border pt-5">
                                    <SectionHeading level={3} variant="strong">
                                        Price per use
                                    </SectionHeading>
                                    {draft.prices.map((item, index) => (
                                        <div
                                            key={index}
                                            className="grid items-end gap-3 rounded-box border border-box-border p-3 sm:grid-cols-2 lg:grid-cols-4"
                                        >
                                            <Field
                                                label="Resource"
                                                htmlFor={`price-${index}-resource`}
                                            >
                                                <Select
                                                    labelText={`Price ${index + 1} resource`}
                                                    value={item.resource}
                                                    options={[
                                                        {
                                                            value: "credits",
                                                            label: "Credits",
                                                        },
                                                        {
                                                            value: "counter",
                                                            label: "Counter",
                                                        },
                                                    ]}
                                                    onChange={(value) =>
                                                        editPrice(index, {
                                                            resource:
                                                                value as Price["resource"],
                                                            payer:
                                                                value ===
                                                                "credits"
                                                                    ? "gang"
                                                                    : "fighter",
                                                        })
                                                    }
                                                />
                                            </Field>
                                            {item.resource === "counter" ? (
                                                <Field
                                                    label="Counter"
                                                    htmlFor={`price-${index}-counter`}
                                                >
                                                    <Select
                                                        labelText={`Price ${index + 1} counter`}
                                                        value={item.counter}
                                                        options={props.counters}
                                                        onChange={(value) =>
                                                            editPrice(index, {
                                                                counter: value,
                                                            })
                                                        }
                                                    />
                                                </Field>
                                            ) : (
                                                <div className={field}>
                                                    <Text
                                                        as="span"
                                                        variant="compact"
                                                        className="block"
                                                    >
                                                        Paid by
                                                    </Text>
                                                    <Text
                                                        variant="small"
                                                        className="py-2"
                                                    >
                                                        Gang
                                                    </Text>
                                                </div>
                                            )}
                                            <Field
                                                label="Amount"
                                                htmlFor={`price-${index}-amount`}
                                            >
                                                <Input
                                                    aria-label={`Price ${index + 1} amount`}
                                                    type="number"
                                                    min="1"
                                                    value={item.amount}
                                                    onChange={(event) =>
                                                        editPrice(index, {
                                                            amount: event.target
                                                                .value,
                                                        })
                                                    }
                                                    placeholder="Enter amount"
                                                />
                                            </Field>
                                            <div className="flex gap-2">
                                                {item.resource ===
                                                    "counter" && (
                                                    <NativeSelect
                                                        aria-label="Paid by"
                                                        value={item.payer}
                                                        onChange={(event) =>
                                                            editPrice(index, {
                                                                payer: event
                                                                    .target
                                                                    .value as Price["payer"],
                                                            })
                                                        }
                                                    >
                                                        <option value="fighter">
                                                            Fighter
                                                        </option>
                                                        <option value="gang">
                                                            Gang
                                                        </option>
                                                    </NativeSelect>
                                                )}
                                                <Button
                                                    variant="ghost"
                                                    aria-label="Remove price part"
                                                    onClick={() =>
                                                        update({
                                                            prices: draft.prices.filter(
                                                                (_, i) =>
                                                                    i !== index,
                                                            ),
                                                        })
                                                    }
                                                >
                                                    Remove
                                                </Button>
                                            </div>
                                        </div>
                                    ))}
                                    <Button
                                        variant="ghost"
                                        onClick={() =>
                                            update({
                                                prices: [
                                                    ...draft.prices,
                                                    {
                                                        resource: "credits",
                                                        payer: "gang",
                                                        counter: "",
                                                        amount: "",
                                                    },
                                                ],
                                            })
                                        }
                                    >
                                        + Add another part
                                    </Button>
                                </section>
                            )}
                            {draft.useMode === "battle" && (
                                <Field
                                    label="Minimum XP in one battle"
                                    htmlFor="minimum-battle-xp"
                                >
                                    <Input
                                        id="minimum-battle-xp"
                                        type="number"
                                        min="1"
                                        value={draft.minimumXp}
                                        onChange={(event) =>
                                            update({
                                                minimumXp: event.target.value,
                                            })
                                        }
                                    />
                                    <Text variant="supporting">
                                        Corrections below this award put an
                                        unused choice on hold. Undo a completed
                                        result before lowering its award.
                                    </Text>
                                </Field>
                            )}
                            {draft.useMode === "rank" && (
                                <div className="grid gap-4 sm:grid-cols-2">
                                    <Field
                                        label="Counter"
                                        htmlFor={"rank-counter"}
                                    >
                                        <Select
                                            labelText="Rank counter"
                                            value={draft.rankCounter}
                                            options={props.counters}
                                            onChange={(value) =>
                                                update({
                                                    rankCounter: value,
                                                    rankTable: "",
                                                })
                                            }
                                        />
                                    </Field>
                                    <Field
                                        label="Rank table"
                                        htmlFor={"rank-table"}
                                    >
                                        <Select
                                            labelText="Rank table"
                                            value={draft.rankTable}
                                            options={props.rankTables.filter(
                                                (row) =>
                                                    row.counter ===
                                                    draft.rankCounter,
                                            )}
                                            onChange={(value) =>
                                                update({ rankTable: value })
                                            }
                                        />
                                    </Field>
                                    <Text
                                        variant="supporting"
                                        className="sm:col-span-2"
                                    >
                                        The action tracks this counter. Each
                                        fighter earns uses from the rank table
                                        it holds. Selecting a table here does
                                        not grant it to anyone.
                                    </Text>
                                </div>
                            )}
                        </>
                    )}
                    {step === 2 && (
                        <>
                            <Text variant="supporting">
                                Add what the action can do. If there is more
                                than one outcome, the player chooses one.
                            </Text>
                            {draft.outcomes.length === 0 && (
                                <Text
                                    variant="supporting"
                                    className="rounded-box border border-dashed border-box-border p-4"
                                >
                                    No outcomes yet. Add at least one result.
                                </Text>
                            )}
                            {draft.outcomes.map((outcome, index) => (
                                <section
                                    key={index}
                                    className="space-y-4 rounded-box border border-box-border p-4"
                                >
                                    <div className="flex items-start justify-between gap-3">
                                        <div>
                                            <Text variant="eyebrow">
                                                Outcome {index + 1}
                                            </Text>
                                            <SectionHeading
                                                level={3}
                                                variant="strong"
                                            >
                                                {outcome.existing
                                                    ? props.outcomes.find(
                                                          (row) =>
                                                              row.value ===
                                                              outcome.existing,
                                                      )?.label
                                                    : outcome.name ||
                                                      "New outcome"}
                                            </SectionHeading>
                                        </div>
                                        <div className="flex flex-wrap gap-1">
                                            <Button
                                                variant="ghost"
                                                aria-label="Move outcome up"
                                                disabled={index === 0}
                                                onClick={() => {
                                                    const rows = [
                                                        ...draft.outcomes,
                                                    ];
                                                    [
                                                        rows[index - 1],
                                                        rows[index],
                                                    ] = [
                                                        rows[index],
                                                        rows[index - 1],
                                                    ];
                                                    update({ outcomes: rows });
                                                }}
                                            >
                                                ↑
                                            </Button>
                                            <Button
                                                variant="ghost"
                                                aria-label="Move outcome down"
                                                disabled={
                                                    index ===
                                                    draft.outcomes.length - 1
                                                }
                                                onClick={() => {
                                                    const rows = [
                                                        ...draft.outcomes,
                                                    ];
                                                    [
                                                        rows[index + 1],
                                                        rows[index],
                                                    ] = [
                                                        rows[index],
                                                        rows[index + 1],
                                                    ];
                                                    update({ outcomes: rows });
                                                }}
                                            >
                                                ↓
                                            </Button>
                                            <Button
                                                variant="ghost"
                                                onClick={() =>
                                                    update({
                                                        outcomes:
                                                            draft.outcomes.filter(
                                                                (_, i) =>
                                                                    i !== index,
                                                            ),
                                                    })
                                                }
                                            >
                                                Remove
                                            </Button>
                                        </div>
                                    </div>
                                    {draft.requiresEndedCycle && (
                                        <div className="grid gap-4 sm:grid-cols-2">
                                            <Field
                                                label="Offer this outcome"
                                                htmlFor={`eligibility-${index}`}
                                            >
                                                <NativeSelect
                                                    id={`eligibility-${index}`}
                                                    value={
                                                        outcome.eligibilityCounter
                                                    }
                                                    onChange={(event) =>
                                                        editOutcome(index, {
                                                            eligibilityCounter:
                                                                event.target
                                                                    .value,
                                                        })
                                                    }
                                                >
                                                    <option value="">
                                                        To every model with this
                                                        action
                                                    </option>
                                                    {props.counters.map(
                                                        (counter) => (
                                                            <option
                                                                key={
                                                                    counter.value
                                                                }
                                                                value={
                                                                    counter.value
                                                                }
                                                            >
                                                                When{" "}
                                                                {counter.label}{" "}
                                                                is positive
                                                            </option>
                                                        ),
                                                    )}
                                                </NativeSelect>
                                            </Field>
                                            <Field
                                                label="Cycle allowance"
                                                htmlFor={`allowance-${index}`}
                                            >
                                                <NativeSelect
                                                    id={`allowance-${index}`}
                                                    value={
                                                        outcome.additionalUse
                                                            ? "additional"
                                                            : "ordinary"
                                                    }
                                                    onChange={(event) =>
                                                        editOutcome(index, {
                                                            additionalUse:
                                                                event.target
                                                                    .value ===
                                                                "additional",
                                                        })
                                                    }
                                                >
                                                    <option value="ordinary">
                                                        Uses the ordinary action
                                                    </option>
                                                    <option value="additional">
                                                        One additional use per
                                                        model
                                                    </option>
                                                </NativeSelect>
                                            </Field>
                                        </div>
                                    )}
                                    {outcome.existing ? (
                                        <Field
                                            label="Existing outcome"
                                            htmlFor={`outcome-${index}-existing`}
                                        >
                                            <Select
                                                labelText={`Outcome ${index + 1} existing result`}
                                                value={outcome.existing}
                                                options={props.outcomes}
                                                onChange={(value) =>
                                                    editOutcome(index, {
                                                        existing: value,
                                                    })
                                                }
                                            />
                                            <Text variant="supporting">
                                                {outcomeDetail(outcome, props)}
                                            </Text>
                                        </Field>
                                    ) : (
                                        <>
                                            <Field
                                                label="Outcome name"
                                                htmlFor={`outcome-${index}-name`}
                                            >
                                                <Input
                                                    aria-label={`Outcome ${index + 1} name`}
                                                    value={outcome.name}
                                                    onChange={(event) =>
                                                        editOutcome(index, {
                                                            name: event.target
                                                                .value,
                                                        })
                                                    }
                                                    placeholder="e.g. Clear glitches"
                                                />
                                                <Text variant="caption">
                                                    Shown when the action has
                                                    more than one possible
                                                    result.
                                                </Text>
                                            </Field>
                                            <Field
                                                label="What happens?"
                                                htmlFor={`outcome-${index}-operation`}
                                            >
                                                <Select
                                                    labelText={`Outcome ${index + 1} operation`}
                                                    value={outcome.operation}
                                                    options={[
                                                        {
                                                            value: "treat_model",
                                                            label: "Treat another fighter",
                                                        },
                                                        {
                                                            value: "change_fittings",
                                                            label: "Change fitted equipment",
                                                        },
                                                        {
                                                            value: "improve_weapon",
                                                            label: "Improve an owned weapon",
                                                        },
                                                        {
                                                            value: "modify_weapon_profile",
                                                            label: "Modify an equipped weapon profile",
                                                        },
                                                        {
                                                            value: "model_check",
                                                            label: "Test a characteristic for another fighter",
                                                        },
                                                        {
                                                            value: "roll_for_result",
                                                            label: "Roll for a result",
                                                        },
                                                        {
                                                            value: "collect_boon",
                                                            label: "Collect an asset boon",
                                                        },
                                                        {
                                                            value: "record_action",
                                                            label: "Record action only",
                                                        },
                                                        {
                                                            value: "generate_tactic",
                                                            label: "Generate a Gang Tactic",
                                                        },
                                                        {
                                                            value: "remove_effects",
                                                            label: "Remove selected lasting effects",
                                                        },
                                                        {
                                                            value: "augment",
                                                            label: "Augment a carried item",
                                                        },
                                                        {
                                                            value: "advancement",
                                                            label: "Resolve advancement",
                                                        },
                                                        {
                                                            value: "changes",
                                                            label: "Apply changes",
                                                        },
                                                    ]}
                                                    onChange={(value) =>
                                                        editOutcome(index, {
                                                            operation:
                                                                value as Outcome["operation"],
                                                            ...(value ===
                                                                "modify_weapon_profile" &&
                                                                !outcome.weaponSection &&
                                                                props.equippedRanged),
                                                        })
                                                    }
                                                />
                                            </Field>
                                            {outcome.operation ===
                                                "change_fittings" && (
                                                <FittingFields
                                                    outcome={outcome}
                                                    options={props}
                                                    onChange={(patch) =>
                                                        editOutcome(
                                                            index,
                                                            patch,
                                                        )
                                                    }
                                                />
                                            )}
                                            {outcome.operation ===
                                                "improve_weapon" && (
                                                <ImprovementFields
                                                    outcome={outcome}
                                                    options={props}
                                                    onChange={(v) =>
                                                        editOutcome(index, v)
                                                    }
                                                />
                                            )}
                                            {outcome.operation ===
                                                "modify_weapon_profile" && (
                                                <WeaponOutcome
                                                    outcome={outcome}
                                                    options={props}
                                                    onChange={(fields) =>
                                                        editOutcome(
                                                            index,
                                                            fields,
                                                        )
                                                    }
                                                />
                                            )}
                                            {choosesFighter(outcome) && (
                                                <FighterChoiceDetailsEditor
                                                    headingLevel={4}
                                                    values={
                                                        outcome.fighterDetails ?? [
                                                            "condition",
                                                        ]
                                                    }
                                                    counters={props.counters}
                                                    onChange={(
                                                        fighterDetails,
                                                    ) =>
                                                        editOutcome(index, {
                                                            fighterDetails,
                                                        })
                                                    }
                                                />
                                            )}
                                            {outcome.operation ===
                                                "treat_model" && (
                                                <>
                                                    <Field
                                                        label="Target model type"
                                                        htmlFor={`treat-type-${index}`}
                                                    >
                                                        <Select
                                                            labelText="Target model type"
                                                            id={`treat-type-${index}`}
                                                            value={
                                                                outcome.otherModelType ||
                                                                ""
                                                            }
                                                            options={
                                                                props.modelTypes ||
                                                                []
                                                            }
                                                            onChange={(
                                                                otherModelType,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        otherModelType,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Lasting effect type"
                                                        htmlFor={`treat-slot-${index}`}
                                                    >
                                                        <Select
                                                            labelText="Lasting effect type"
                                                            id={`treat-slot-${index}`}
                                                            value={
                                                                outcome.slotType
                                                            }
                                                            options={
                                                                props.effectTypes ||
                                                                []
                                                            }
                                                            onChange={(
                                                                slotType,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        slotType,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Critical care rules"
                                                        htmlFor={`care-rules-${index}`}
                                                    >
                                                        <Select
                                                            id={`care-rules-${index}`}
                                                            labelText="Critical care rules"
                                                            value={
                                                                outcome.medicalCare ||
                                                                ""
                                                            }
                                                            options={
                                                                props.medicalCare ||
                                                                []
                                                            }
                                                            placeholder="No paid critical care"
                                                            onChange={(
                                                                medicalCare,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        medicalCare,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Successful D6 roll"
                                                        htmlFor={`treat-roll-${index}`}
                                                    >
                                                        <Input
                                                            id={`treat-roll-${index}`}
                                                            type="number"
                                                            min={1}
                                                            max={6}
                                                            value={
                                                                outcome.threshold ||
                                                                ""
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        threshold:
                                                                            event
                                                                                .target
                                                                                .value,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        variant="toggle"
                                                        label="Restrict eligible profiles"
                                                        htmlFor={`treat-restrict-${index}`}
                                                    >
                                                        <Checkbox
                                                            id={`treat-restrict-${index}`}
                                                            checked={
                                                                !!outcome.restrictProfiles
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        restrictProfiles:
                                                                            event
                                                                                .target
                                                                                .checked,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    {outcome.restrictProfiles && (
                                                        <Field
                                                            label="Eligible profiles"
                                                            htmlFor={`treat-profiles-${index}`}
                                                        >
                                                            <NativeSelect
                                                                multiple
                                                                id={`treat-profiles-${index}`}
                                                                value={
                                                                    outcome.targetProfiles ||
                                                                    []
                                                                }
                                                                onChange={(
                                                                    event,
                                                                ) =>
                                                                    editOutcome(
                                                                        index,
                                                                        {
                                                                            targetProfiles:
                                                                                Array.from(
                                                                                    event
                                                                                        .target
                                                                                        .selectedOptions,
                                                                                    (
                                                                                        option,
                                                                                    ) =>
                                                                                        option.value,
                                                                                ),
                                                                        },
                                                                    )
                                                                }
                                                            >
                                                                {(
                                                                    props.profiles ||
                                                                    []
                                                                ).map((row) => (
                                                                    <option
                                                                        key={
                                                                            row.value
                                                                        }
                                                                        value={
                                                                            row.value
                                                                        }
                                                                    >
                                                                        {
                                                                            row.label
                                                                        }
                                                                    </option>
                                                                ))}
                                                            </NativeSelect>
                                                        </Field>
                                                    )}
                                                    <Field
                                                        variant="toggle"
                                                        label="Critical targets recover without rolling"
                                                        htmlFor={`treat-critical-${index}`}
                                                    >
                                                        <Checkbox
                                                            id={`treat-critical-${index}`}
                                                            checked={
                                                                !!outcome.recoverCritical
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        recoverCritical:
                                                                            event
                                                                                .target
                                                                                .checked,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                </>
                                            )}
                                            {outcome.operation ===
                                                "model_check" && (
                                                <>
                                                    <Field
                                                        label="Target model type"
                                                        htmlFor={`model-check-0-${index}`}
                                                    >
                                                        <Select
                                                            id={`model-check-0-${index}`}
                                                            labelText="Target model type"
                                                            value={
                                                                outcome.otherModelType ||
                                                                ""
                                                            }
                                                            options={
                                                                props.modelTypes ||
                                                                []
                                                            }
                                                            onChange={(
                                                                otherModelType,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        otherModelType,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Eligible subtypes"
                                                        htmlFor={`model-check-1-${index}`}
                                                    >
                                                        <NativeSelect
                                                            id={`model-check-1-${index}`}
                                                            aria-label="Eligible subtypes"
                                                            multiple
                                                            value={
                                                                outcome.targetSubtypes ||
                                                                []
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        targetSubtypes:
                                                                            Array.from(
                                                                                event
                                                                                    .target
                                                                                    .selectedOptions,
                                                                                (
                                                                                    option,
                                                                                ) =>
                                                                                    option.value,
                                                                            ),
                                                                    },
                                                                )
                                                            }
                                                        >
                                                            {(
                                                                props.subtypes ||
                                                                []
                                                            ).map((option) => (
                                                                <option
                                                                    key={
                                                                        option.value
                                                                    }
                                                                    value={
                                                                        option.value
                                                                    }
                                                                >
                                                                    {
                                                                        option.label
                                                                    }
                                                                </option>
                                                            ))}
                                                        </NativeSelect>
                                                    </Field>
                                                    <Field
                                                        variant="toggle"
                                                        htmlFor={`exclude-recovery-${index}`}
                                                        label="Exclude fighters in Recovery"
                                                    >
                                                        <Checkbox
                                                            id={`exclude-recovery-${index}`}

                                                            checked={
                                                                !!outcome.excludeRecovery
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        excludeRecovery:
                                                                            event
                                                                                .target
                                                                                .checked,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Acting fighter’s characteristic"
                                                        htmlFor={`model-check-2-${index}`}
                                                    >
                                                        <Select
                                                            id={`model-check-2-${index}`}
                                                            labelText="Acting fighter’s characteristic"
                                                            value={
                                                                outcome.checkStat ||
                                                                ""
                                                            }
                                                            options={
                                                                props.stats ||
                                                                []
                                                            }
                                                            onChange={(
                                                                checkStat,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        checkStat,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Check results"
                                                        htmlFor={`check-mode-${index}`}
                                                    >
                                                        <Select
                                                            id={`check-mode-${index}`}
                                                            labelText="Check results"
                                                            value={
                                                                outcome.checkMode ||
                                                                "counter"
                                                            }
                                                            options={[
                                                                {
                                                                    value: "counter",
                                                                    label: "Change a counter",
                                                                },
                                                                {
                                                                    value: "fighter",
                                                                    label: "Change the fighter",
                                                                },
                                                            ]}
                                                            onChange={(
                                                                checkMode,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        checkMode,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    {outcome.checkMode ===
                                                    "fighter" ? (
                                                        <FighterResultOptions
                                                            value={outcome}
                                                            props={props}
                                                            change={(patch) =>
                                                                editOutcome(
                                                                    index,
                                                                    patch,
                                                                )
                                                            }
                                                        />
                                                    ) : (
                                                        <>
                                                            <Field
                                                                label="Target fighter’s counter"
                                                                htmlFor={`model-check-3-${index}`}
                                                            >
                                                                <Select
                                                                    id={`model-check-3-${index}`}
                                                                    labelText="Target fighter’s counter"
                                                                    value={
                                                                        outcome.checkCounter ||
                                                                        ""
                                                                    }
                                                                    options={
                                                                        props.counters
                                                                    }
                                                                    onChange={(
                                                                        checkCounter,
                                                                    ) =>
                                                                        editOutcome(
                                                                            index,
                                                                            {
                                                                                checkCounter,
                                                                            },
                                                                        )
                                                                    }
                                                                />
                                                            </Field>
                                                            <Field
                                                                label="Change on a pass"
                                                                htmlFor={`model-check-4-${index}`}
                                                            >
                                                                <Input
                                                                    id={`model-check-4-${index}`}
                                                                    aria-label="Change on a pass"
                                                                    type="number"
                                                                    value={
                                                                        outcome.passAmount ||
                                                                        ""
                                                                    }
                                                                    onChange={(
                                                                        event,
                                                                    ) =>
                                                                        editOutcome(
                                                                            index,
                                                                            {
                                                                                passAmount:
                                                                                    event
                                                                                        .target
                                                                                        .value,
                                                                            },
                                                                        )
                                                                    }
                                                                />
                                                            </Field>
                                                            <Field
                                                                label="Change on a failure"
                                                                htmlFor={`model-check-5-${index}`}
                                                            >
                                                                <Input
                                                                    id={`model-check-5-${index}`}
                                                                    aria-label="Change on a failure"
                                                                    type="number"
                                                                    value={
                                                                        outcome.failAmount ||
                                                                        ""
                                                                    }
                                                                    onChange={(
                                                                        event,
                                                                    ) =>
                                                                        editOutcome(
                                                                            index,
                                                                            {
                                                                                failAmount:
                                                                                    event
                                                                                        .target
                                                                                        .value,
                                                                            },
                                                                        )
                                                                    }
                                                                />
                                                            </Field>
                                                        </>
                                                    )}
                                                </>
                                            )}
                                            {outcome.operation ===
                                                "remove_effects" && (
                                                <>
                                                    <Field
                                                        label="Lasting effect type"
                                                        htmlFor={`effect-type-${index}`}
                                                    >
                                                        <Select
                                                            id={`effect-type-${index}`}
                                                            labelText="Lasting effect type"
                                                            value={
                                                                outcome.slotType
                                                            }
                                                            options={
                                                                props.effectTypes ||
                                                                []
                                                            }
                                                            onChange={(
                                                                slotType,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        slotType,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Credits per effect"
                                                        htmlFor={`effect-price-${index}`}
                                                    >
                                                        <Input
                                                            id={`effect-price-${index}`}
                                                            type="number"
                                                            min={0}
                                                            value={
                                                                outcome.unitPrice ||
                                                                ""
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        unitPrice:
                                                                            event
                                                                                .target
                                                                                .value,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Timing guidance"
                                                        htmlFor={`effect-guidance-${index}`}
                                                    >
                                                        <Input
                                                            id={`effect-guidance-${index}`}
                                                            maxLength={300}
                                                            value={
                                                                outcome.guidance ||
                                                                ""
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        guidance:
                                                                            event
                                                                                .target
                                                                                .value,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Model to treat"
                                                        htmlFor={`target-${index}`}
                                                    >
                                                        <Select
                                                            id={`target-${index}`}
                                                            value={
                                                                outcome.otherModelType ||
                                                                ""
                                                            }
                                                            labelText="Model to treat"
                                                            placeholder="Acting model"
                                                            options={(
                                                                props.modelTypes ||
                                                                []
                                                            ).map((type) => ({
                                                                value: type.value,
                                                                label:
                                                                    "Another " +
                                                                    type.label,
                                                            }))}
                                                            onChange={(
                                                                otherModelType,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        otherModelType,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <Field
                                                        label="Selection discount"
                                                        htmlFor={`discount-${index}`}
                                                    >
                                                        <Select
                                                            id={`discount-${index}`}
                                                            value={
                                                                outcome.discountCounter ||
                                                                ""
                                                            }
                                                            labelText="Selection discount"
                                                            placeholder="No discount"
                                                            options={
                                                                props.counters
                                                            }
                                                            onChange={(
                                                                discountCounter,
                                                            ) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        discountCounter,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                    </Field>
                                                    <label className="flex gap-2">
                                                        <Checkbox
                                                            checked={
                                                                !!outcome.excludeCritical
                                                            }
                                                            onChange={(e) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        excludeCritical:
                                                                            e
                                                                                .target
                                                                                .checked,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                        Exclude critical effects
                                                    </label>
                                                    <label className="flex gap-2">
                                                        <Checkbox
                                                            checked={
                                                                !!outcome.clearCritical
                                                            }
                                                            onChange={(event) =>
                                                                editOutcome(
                                                                    index,
                                                                    {
                                                                        clearCritical:
                                                                            event
                                                                                .target
                                                                                .checked,
                                                                    },
                                                                )
                                                            }
                                                        />
                                                        Return the model to
                                                        Active when its last
                                                        critical effect is
                                                        removed
                                                    </label>
                                                </>
                                            )}
                                            {outcome.operation ===
                                                "augment" && (
                                                <Field
                                                    label="Tier slot type"
                                                    htmlFor={`outcome-${index}-tier-slot`}
                                                >
                                                    <Select
                                                        labelText={`Outcome ${index + 1} tier slot type`}
                                                        value={outcome.slotType}
                                                        options={
                                                            props.slotTypes
                                                        }
                                                        onChange={(value) =>
                                                            editOutcome(index, {
                                                                slotType: value,
                                                            })
                                                        }
                                                    />
                                                </Field>
                                            )}
                                            {outcome.operation ===
                                                "advancement" && (
                                                <Field
                                                    label="Advancement slot"
                                                    htmlFor={`outcome-${index}-advancement-slot`}
                                                >
                                                    <Select
                                                        labelText={`Outcome ${index + 1} advancement slot`}
                                                        value={outcome.slot}
                                                        options={props.slots}
                                                        onChange={(value) =>
                                                            editOutcome(index, {
                                                                slot: value,
                                                            })
                                                        }
                                                    />
                                                </Field>
                                            )}
                                            {outcome.operation ===
                                                "roll_for_result" && (
                                                <RollEditor
                                                    options={props}
                                                    picklists={
                                                        props.gangPicklists ||
                                                        []
                                                    }
                                                    actions={
                                                        props.postCycleActions ||
                                                        []
                                                    }
                                                    table={outcome.table}
                                                    number={index + 1}
                                                    counters={props.counters}
                                                    save={(table) =>
                                                        editOutcome(index, {
                                                            table,
                                                        })
                                                    }
                                                />
                                            )}
                                            {outcome.operation ===
                                                "collect_boon" && (
                                                <BoonEditor
                                                    value={outcome}
                                                    types={
                                                        props.boonTypes || []
                                                    }
                                                    index={index}
                                                    edit={(patch) =>
                                                        editOutcome(
                                                            index,
                                                            patch,
                                                        )
                                                    }
                                                />
                                            )}
                                            {(outcome.operation ===
                                                "collect_boon" ||
                                                outcome.operation ===
                                                    "record_action") && (
                                                <Field
                                                    label="Player guidance"
                                                    htmlFor={`record-guidance-${index}`}
                                                >
                                                    <Input
                                                        id={`record-guidance-${index}`}
                                                        maxLength={300}
                                                        value={
                                                            outcome.guidance ||
                                                            ""
                                                        }
                                                        onChange={(event) =>
                                                            editOutcome(index, {
                                                                guidance:
                                                                    event.target
                                                                        .value,
                                                            })
                                                        }
                                                    />
                                                </Field>
                                            )}
                                            {outcome.operation ===
                                                "changes" && (
                                                <Stack>
                                                    <SectionHeading
                                                        level={4}
                                                        variant="emphasis"
                                                    >
                                                        Changes
                                                    </SectionHeading>
                                                    <ol className="list-decimal space-y-2 pl-5">
                                                        {outcome.changes.map(
                                                            (change, at) => (
                                                                <OutcomeChange
                                                                    key={at}
                                                                    change={
                                                                        change
                                                                    }
                                                                    outcomeNumber={
                                                                        index +
                                                                        1
                                                                    }
                                                                    number={
                                                                        at + 1
                                                                    }
                                                                    counters={
                                                                        props.counters
                                                                    }
                                                                    slotTypes={
                                                                        props.slotTypes
                                                                    }
                                                                    onChange={(
                                                                        fields,
                                                                    ) =>
                                                                        editOutcome(
                                                                            index,
                                                                            {
                                                                                changes:
                                                                                    outcome.changes.map(
                                                                                        (
                                                                                            row,
                                                                                            i,
                                                                                        ) =>
                                                                                            i ===
                                                                                            at
                                                                                                ? {
                                                                                                      ...row,
                                                                                                      ...fields,
                                                                                                  }
                                                                                                : row,
                                                                                    ),
                                                                            },
                                                                        )
                                                                    }
                                                                    onRemove={() =>
                                                                        editOutcome(
                                                                            index,
                                                                            {
                                                                                changes:
                                                                                    outcome.changes.filter(
                                                                                        (
                                                                                            _,
                                                                                            i,
                                                                                        ) =>
                                                                                            i !==
                                                                                            at,
                                                                                    ),
                                                                            },
                                                                        )
                                                                    }
                                                                />
                                                            ),
                                                        )}
                                                    </ol>
                                                    <Button
                                                        variant="ghost"
                                                        onClick={() =>
                                                            editOutcome(index, {
                                                                changes: [
                                                                    ...outcome.changes,
                                                                    {
                                                                        kind: "counter",
                                                                        counter:
                                                                            "",
                                                                        mode: "set",
                                                                        amount: "0",
                                                                        slotType:
                                                                            "",
                                                                    },
                                                                ],
                                                            })
                                                        }
                                                    >
                                                        + Add change
                                                    </Button>
                                                </Stack>
                                            )}
                                        </>
                                    )}
                                </section>
                            ))}
                            <InlineGroup variant="stretch">
                                <Button
                                    variant="primary"
                                    onClick={() =>
                                        update({
                                            outcomes: [
                                                ...draft.outcomes,
                                                {
                                                    existing: "",
                                                    name: "",
                                                    eligibilityCounter: "",
                                                    additionalUse: false,
                                                    operation: "augment",
                                                    slotType: "",
                                                    slot: "",
                                                    changes: [],
                                                },
                                            ],
                                        })
                                    }
                                >
                                    + Create outcome
                                </Button>
                                <Button
                                    variant="default"
                                    disabled={!props.outcomes.length}
                                    onClick={() =>
                                        update({
                                            outcomes: [
                                                ...draft.outcomes,
                                                {
                                                    existing:
                                                        props.outcomes[0].value,
                                                    name: "",
                                                    eligibilityCounter: "",
                                                    additionalUse: false,
                                                    operation: "augment",
                                                    slotType: "",
                                                    slot: "",
                                                    changes: [],
                                                },
                                            ],
                                        })
                                    }
                                >
                                    Use existing outcome
                                </Button>
                            </InlineGroup>
                            {canWarn && (
                                <Field
                                    variant="toggle"
                                    htmlFor="selected-fighter-warning"
                                    label="Warn if the selected fighter takes an action this cycle"
                                >
                                    <Checkbox
                                        id="selected-fighter-warning"
                                        checked={
                                            draft.warnSelectedFighterAction
                                        }
                                        onChange={(event) =>
                                            update({
                                                warnSelectedFighterAction:
                                                    event.target.checked,
                                            })
                                        }
                                    />
                                </Field>
                            )}
                        </>
                    )}
                    {step === 3 && (
                        <>
                            <Text variant="supporting">
                                Check the action, its uses and what each outcome
                                does. You can grant it after creating it.
                            </Text>
                            <div className="divide-y divide-box-border rounded-box border border-box-border">
                                <section className="p-4">
                                    <SectionHeading level={3} variant="summary">
                                        Action
                                    </SectionHeading>
                                    <Text variant="strong" className="mt-2">
                                        {draft.name || "Unnamed action"}
                                    </Text>
                                    <Text variant="small">
                                        {draft.timing === "recruitment"
                                            ? "At recruitment"
                                            : draft.requiresEndedCycle
                                              ? "Post-cycle sequence"
                                              : "After a cycle"}
                                        {draft.requiresEndedCycle &&
                                            draft.cycleFighterLimit !== "" &&
                                            ` · ${draft.cycleFighterLimit} fighters per gang per cycle`}
                                        {canWarn &&
                                            draft.warnSelectedFighterAction &&
                                            " · Warn if the selected fighter also acts"}
                                        {Number(draft.acquisitionPrice) > 0
                                            ? ` · ${draft.acquisitionPrice}¢ to acquire`
                                            : ""}
                                    </Text>
                                </section>
                                <section className="p-4">
                                    <SectionHeading level={3} variant="summary">
                                        Uses
                                    </SectionHeading>
                                    <p className="mt-2">
                                        {draft.useMode === "paid"
                                            ? price
                                                ? `Pay ${price} each time`
                                                : "Price not set"
                                            : price}
                                    </p>
                                </section>
                                <section className="p-4">
                                    <SectionHeading level={3} variant="summary">
                                        Outcomes
                                    </SectionHeading>
                                    {draft.outcomes.map((outcome, index) => (
                                        <div
                                            key={index}
                                            className="mt-3 flex gap-3"
                                        >
                                            <Text as="span" variant="muted">
                                                {index + 1}.
                                            </Text>
                                            <div>
                                                <strong className="block">
                                                    {outcome.existing
                                                        ? props.outcomes.find(
                                                              (row) =>
                                                                  row.value ===
                                                                  outcome.existing,
                                                          )?.label
                                                        : outcome.name ||
                                                          "Unnamed outcome"}
                                                </strong>
                                                <Text
                                                    as="span"
                                                    variant="supporting"
                                                    className="block"
                                                >
                                                    {outcomeDetail(
                                                        outcome,
                                                        props,
                                                    )}
                                                </Text>
                                                {choosesFighter(outcome) && (
                                                    <Text variant="small">
                                                        Fighter choices show{" "}
                                                        {[
                                                            "name and profile",
                                                            ...(
                                                                outcome.fighterDetails ?? [
                                                                    "condition",
                                                                ]
                                                            ).map((value) =>
                                                                value ===
                                                                "condition"
                                                                    ? "condition and lasting injuries"
                                                                    : props.counters.find(
                                                                          (
                                                                              counter,
                                                                          ) =>
                                                                              counter.value ===
                                                                              value,
                                                                      )
                                                                          ?.label ||
                                                                      "a counter",
                                                            ),
                                                        ].join(" · ")}
                                                    </Text>
                                                )}
                                                {draft.requiresEndedCycle && (
                                                    <Text variant="small">
                                                        {outcome.eligibilityCounter &&
                                                            `Requires a positive ${props.counters.find((counter) => counter.value === outcome.eligibilityCounter)?.label} counter. `}
                                                        {outcome.additionalUse
                                                            ? "One additional use per model each cycle."
                                                            : "Uses the ordinary action."}
                                                    </Text>
                                                )}
                                            </div>
                                        </div>
                                    ))}
                                </section>
                            </div>
                            {problems.length ? (
                                <div
                                    role="alert"
                                    className="rounded-box border border-amber-500 p-4"
                                >
                                    <strong>Finish before creating</strong>
                                    <Text
                                        as="ul"
                                        variant="small"
                                        className="mt-2 list-inside list-disc"
                                    >
                                        {problems.map((problem) => (
                                            <li key={problem}>{problem}</li>
                                        ))}
                                    </Text>
                                </div>
                            ) : (
                                <Text variant="small">
                                    Create this action, then grant it to fighter
                                    entries.
                                </Text>
                            )}
                            <input
                                type="hidden"
                                name="draft"
                                value={JSON.stringify({
                                    ...draft,
                                    warnSelectedFighterAction:
                                        canWarn &&
                                        draft.warnSelectedFighterAction,
                                    outcomes: draft.outcomes.map((outcome) => ({
                                        ...outcome,
                                        fighterDetails: choosesFighter(outcome)
                                            ? outcome.fighterDetails
                                            : undefined,
                                    })),
                                })}
                            />
                            <Button
                                type="submit"
                                variant="success"
                                disabled={problems.length > 0}
                            >
                                Create action
                            </Button>
                        </>
                    )}
                </div>
                {notice && (
                    <p
                        role="alert"
                        className="mt-3 text-sm text-red-700 dark:text-red-300"
                    >
                        {notice}
                    </p>
                )}
                <div className="mt-5 flex items-center justify-between gap-3">
                    <div>
                        {step > 0 ? (
                            <Button
                                variant="ghost"
                                onClick={() => setStep(step - 1)}
                            >
                                ← Back
                            </Button>
                        ) : (
                            <ButtonLink
                                href="/n26/authoring/action/"
                                variant="ghost"
                            >
                                Cancel
                            </ButtonLink>
                        )}
                    </div>
                    {step < 3 && (
                        <Button variant="primary" onClick={next}>
                            Continue →
                        </Button>
                    )}
                </div>
            </div>
            <aside className="self-start rounded-box border border-box-border p-5 xl:sticky xl:top-6">
                <Text variant="eyebrow">Player view · approximate</Text>
                <SectionHeading level={2} variant="strong" className="mt-1">
                    {draft.requiresEndedCycle
                        ? "Action in the post-cycle sequence"
                        : "Action on fighter edit"}
                </SectionHeading>
                <div className="mt-4 rounded-box border border-box-border p-4">
                    <div className="flex justify-between gap-3">
                        <strong>{draft.name || "Action name"}</strong>
                        <Text as="span" variant="caption">
                            {draft.timing === "recruitment"
                                ? "At recruitment"
                                : draft.requiresEndedCycle
                                  ? "Post-cycle sequence"
                                  : "After a cycle"}
                        </Text>
                    </div>
                    {price && (
                        <Text variant="small" className="mt-4">
                            <Text as="span" variant="muted">
                                {draft.useMode === "paid"
                                    ? "Price"
                                    : "Available"}
                                :{" "}
                            </Text>
                            <strong>
                                {draft.useMode === "free"
                                    ? "Free"
                                    : draft.useMode === "recruitment"
                                      ? "1 use"
                                      : draft.useMode === "rank"
                                        ? "From ranks"
                                        : price}
                            </strong>
                        </Text>
                    )}
                    <Text
                        as="span"
                        variant="summary"
                        className="mt-4 inline-block"
                    >
                        Start →
                    </Text>
                </div>
                <Text variant="caption" className="mt-3">
                    This preview does not check grants or outcomes.
                </Text>
            </aside>
        </div>
    );
}
