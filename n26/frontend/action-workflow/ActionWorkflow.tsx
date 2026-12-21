import {
    DiceEntry,
    type DiceEntrySpec,
    preferredDice,
    readDice,
    rollPlan,
} from "./DiceEntry";
import { choiceTable, choiceRadioCell, choiceRadioRow } from "./choiceTable";
import {
    type FormEvent,
    type ComponentProps,
    useId,
    useRef,
    useState,
} from "react";
import { flushSync } from "react-dom";
import { fieldErrors, type FormErrors } from "../http/command";
import {
    Alert,
    ActionFacts,
    type ActionFactsData,
    ActionText,
    Text,
    ActionDetail,
    ActionFooterLink,
    ActionAttempts,
    Badge,
    Breadcrumbs,
    BusyControlScope,
    Button,
    ButtonLink,
    Dialog,
    Field,
    FieldErrors,
    CheckboxCard,
    FlowProgress,
    type FlowStep,
    FormActions,
    FormSection,
    HelpPopover,
    Input,
    LiveRegion,
    NativeSelect,
    PaymentFigures,
    RadioCard,
    RadioCards,
    RadioOption,
    Table,
    RollResult,
    SectionHeading,
    Tally,
    WorkflowPage,
    TickList,
    TickListOption,
    choiceRecipes,
    useWorkflowForm,
    Stack,
} from "../ui";
import type { AdvancementRollProps } from "./rollTypes";

import {
    FittingChoices,
    fittingSummary,
    canReviewFittings,
    type FittingOptions,
} from "./FittingChoices";

type Values = Record<string, string>;
type Roll = AdvancementRollProps;
type WeaponProfileChoice = {
    value: string;
    fighter: string;
    fighterKey: string;
    weapon: string;
    weaponKey: string;
    weaponRating?: number;
    profile: string;
    traits?: string;
    profileDetails?: {
        name: string;
        traits: string[];
        reason: string;
        changes: { label: string; value: string }[];
    }[];
    stat_changes: { label: string; value: string }[];
    trait_changes: string[];
    reason: string;
};
type FighterChoice = {
    value: string;
    label: string;
    profile: string;
    details: string[];
};
type Facts = ActionFactsData & {
    diceEntry?: DiceEntrySpec;
    earned_threshold?: string;
    back_href?: string;
    resume_href?: string;
    back_label?: string;
    done_href?: string;
    tactics_href?: string;
    weapon_bearer_href?: string;
    weapon_bearer_label?: string;
    medicalOptions?: {
        basePrice: number;
        supplyPrice: number;
        discount: number;
        discountSource: string;
        supplyDiscount: number;
        suppliers: { key: string; label: string }[];
        balance: number | null;
    } | null;
    wholeWeapons?: boolean;
    fittings?: FittingOptions | null;
    weaponProfiles?: WeaponProfileChoice[] | null;
    modelChoices?: FighterChoice[] | null;
    requireTargetSelection?: boolean;
    tacticTables?:
        | { value: string; label: string; description: string; full: boolean }[]
        | null;
    visit_href?: string;
    blocked_visit_href?: string;
    cancel_href?: string;
    undo_href?: string;
    tracking_unavailable?: boolean;
    submit_label?: string;
    submit_variant?: ComponentProps<typeof Button>["variant"];
    roll_value?: number;
    advancement_title?: string;
    roll_explanation?: string;
    threshold_roll?: boolean;
    promotion_description?: string;
    decline_promotion?: boolean;
    skill_random?: boolean;
    skill_resolved?: boolean;
    skill_selected?: string;
    skill_title?: string;
    skill_description?: string;
    skill_confirmation?: string;
    skill_selected_group?: string;
    skill_empty?: string;
    recovery_only?: boolean;
    steps: FlowStep[];
    prices: {
        label: string;
        available: string;
        price: string;
        remaining: string;
    }[];
    outcomes: { key: string; name: string; description: string }[];
    effectSelection?: {
        choices: {
            key: string;
            label: string;
            patient?: string;
            patientName?: string;
            disabled?: boolean;
        }[];
        patients?: FighterChoice[];
        anotherModel?: boolean;
        discount?: number;
        discountSource?: string;
        guidance: string;
        unitPrice: number;
        type: string;
    } | null;
    items: {
        key: string;
        name: string;
        current: string;
        tier: string;
        effect: string;
        before: number;
        after: number;
    }[];
    advancements: {
        key: string;
        name: string;
        minimum: number | null;
        rating: number;
        forcedRandom: boolean;
    }[];
    roll: Roll | null;
    skillRoll: Roll | null;
    skillResultRoll?: {
        total: number;
        resultName: string | null;
        unavailableReason: string | null;
    } | null;
    skillGroups: {
        key: string;
        name: string;
        skills: { key: string; name: string }[];
    }[];
    attempts: {
        roll: number;
        result_name: string | null;
        is_available: boolean;
        unavailable_reason: string | null;
    }[];
};
export type ActionWorkflowProps = {
    title: string;
    modelName: string;
    gangName: string;
    gangHref: string;
    modelHref: string;
    postCycleHref?: string;
    postCycleName?: string;
    facts: Facts;
    values: Values;
    errors: FormErrors;
    initialConflict: boolean;
    fields: string[];
    hiddenFields: string[];
    action: string;
    commandHref: string;
    displayHref: string;
    csrfToken: string;
    recoveryKey: string;
    draftKey: string;
    draftScope: string;
    recoveryHref: string;
    signInHref: string;
    onNavigate?: (url: string) => void;
    dialog?: {
        fromHistory: boolean;
        dismiss: (recovering: boolean, confirmed?: string) => void;
        onPending: (value: boolean) => void;
        saved: (url: string, facts: SavedFacts, notices: string[]) => void;
    };
};
const metadata = [
    "draft_key",
    "gang_id",
    "command_key",
    "revision",
    "target_kind",
    "target_id",
    "target_step",
    "target_allowance",
    "target_pick",
    "target_allowance_present",
    "target_pick_present",
    "submitted_summary",
];

type SavedFacts = {
    counterAward?: { amount: number; name: string } | null;
    action: string;
    record: string;
    revision: number | null;
    state: string;
    outcome: string;
    selection: string;
    rolls: { roll: number; dice: string }[];
    skill_attempt?: {
        roll: number;
        result_name: string | null;
        is_available: boolean;
    } | null;
};
function ImprovementChanges({ choice }: { choice: WeaponProfileChoice }) {
    const groups = choice.profileDetails ?? [];
    if (choice.reason && groups.every((group) => !group.reason))
        return <>{choice.reason}</>;
    return (
        <Stack spacing="compact">
            {groups.map((profile, index) => (
                <div key={index}>
                    {profile.name && <div>{profile.name}</div>}
                    {profile.reason ? (
                        profile.reason
                    ) : choice.reason ? (
                        "Eligible"
                    ) : profile.changes.length ? (
                        <ul className="list-disc pl-5">
                            {profile.changes.map((line, j) => (
                                <li key={j}>
                                    {line.label}:{" "}
                                    <span className="inline-block">
                                        {line.value}
                                    </span>
                                </li>
                            ))}
                        </ul>
                    ) : (
                        "No change"
                    )}
                </div>
            ))}
        </Stack>
    );
}

function OwnedWeaponChoices({
    rows,
    value,
    frozen,
    errors,
    onChange,
}: {
    rows: WeaponProfileChoice[];
    value: string;
    frozen: boolean;
    errors?: string[];
    onChange: (value: string) => void;
}) {
    const weapons = Array.from(
        new Map(rows.map((row) => [row.weaponKey, row])).values(),
    );
    const availableWeapons = weapons.filter((weapon) =>
        rows.some((row) => row.weaponKey === weapon.weaponKey && !row.reason),
    );
    const [selected, setSelected] = useState(
        rows.find((row) => row.value === value)?.weaponKey ??
            (availableWeapons.length === 1
                ? availableWeapons[0].weaponKey
                : ""),
    );
    const choices = rows.filter((row) => row.weaponKey === selected);
    function chooseWeapon(key: string) {
        setSelected(key);
        const eligible = rows.filter(
            (row) => row.weaponKey === key && !row.reason,
        );
        onChange(eligible.length === 1 ? eligible[0].value : "");
    }
    return (
        <Stack>
            <FormSection title="Choose a weapon" boxed>
                {weapons.length ? (
                    <Table density="compact" className={choiceTable}>
                        <thead>
                            <tr>
                                <th>Weapon</th>
                                <th className="hidden sm:table-cell">
                                    Location
                                </th>
                                <th>Traits</th>
                                <th className="w-px whitespace-nowrap">
                                    Value
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            {weapons.map((row) => (
                                <tr
                                    key={row.weaponKey}
                                    className={choiceRadioRow}
                                >
                                    <td className={choiceRadioCell}>
                                        <RadioOption
                                            name="weapon"
                                            label={
                                                <>
                                                    {row.weapon}
                                                    <span className="sr-only sm:hidden">
                                                        {" "}
                                                        · {row.fighter}
                                                    </span>
                                                </>
                                            }
                                            value={row.weaponKey}
                                            checked={row.weaponKey === selected}
                                            disabled={frozen}
                                            onChange={() =>
                                                chooseWeapon(row.weaponKey)
                                            }
                                        />
                                        <Text
                                            as="span"
                                            variant="caption"
                                            className="block pl-7 sm:hidden"
                                        >
                                            {row.fighter}
                                        </Text>
                                    </td>
                                    <td className="hidden sm:table-cell">
                                        {row.fighter}
                                    </td>
                                    <td>
                                        <Stack spacing="tight">
                                            {row.profileDetails?.map(
                                                (profile, i) => (
                                                    <div key={i}>
                                                        {profile.name && (
                                                            <span>
                                                                {profile.name}
                                                                :{" "}
                                                            </span>
                                                        )}
                                                        {profile.traits.join(
                                                            " · ",
                                                        ) || "—"}
                                                    </div>
                                                ),
                                            )}
                                        </Stack>
                                    </td>
                                    <td className="whitespace-nowrap">
                                        {row.weaponRating}¢
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                ) : (
                    <Text variant="body">No eligible weapons.</Text>
                )}
            </FormSection>
            {selected && (
                <FormSection title="Choose an improvement" boxed>
                    <Table density="compact" className={choiceTable}>
                        <thead>
                            <tr>
                                <th>Improvement</th>
                                <th>Profile changes</th>
                            </tr>
                        </thead>
                        <tbody>
                            {choices.map((row) => (
                                <tr key={row.value} className={choiceRadioRow}>
                                    <td className={choiceRadioCell}>
                                        <RadioOption
                                            name="selection"
                                            label={row.profile}
                                            value={row.value}
                                            checked={value === row.value}
                                            disabled={!!row.reason || frozen}
                                            onChange={() => onChange(row.value)}
                                        />
                                    </td>
                                    <td>
                                        <ImprovementChanges choice={row} />
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                </FormSection>
            )}
            {errors?.length ? <FieldErrors errors={errors} /> : null}
        </Stack>
    );
}

function WeaponProfiles({
    rows,
    value,
    frozen,
    errors,
    onChange,
}: {
    rows: WeaponProfileChoice[];
    value: string;
    frozen: boolean;
    errors?: string[];
    onChange: (key: string) => void;
}) {
    const filterId = useId();
    const [query, setQuery] = useState("");
    const matches = (row: WeaponProfileChoice, filter: string) =>
        [row.fighter, row.weapon, row.profile, row.traits]
            .join(" ")
            .toLowerCase()
            .includes(filter.trim().toLowerCase());
    const visible = rows.filter((row) => matches(row, query));
    function filterBy(next: string) {
        setQuery(next);
        const selected = rows.find((row) => row.value === value);
        if (selected && !matches(selected, next)) onChange("");
    }
    const groups = new Map<string, WeaponProfileChoice[]>();
    for (const row of visible) {
        const group = groups.get(row.weaponKey) ?? [];
        group.push(row);
        groups.set(row.weaponKey, group);
    }
    const available = Array.from(groups).filter(
        ([, group]) => !group[0].reason,
    );
    const unavailable = Array.from(groups).filter(
        ([, group]) => group[0].reason,
    );
    return (
        <FormSection title="Choose a weapon profile" boxed>
            <Stack>
                {rows.length > 1 && (
                    <Field label="Filter weapons" htmlFor={filterId}>
                        <Input
                            id={filterId}
                            type="search"
                            value={query}
                            disabled={frozen}
                            onChange={(event) => filterBy(event.target.value)}
                        />
                    </Field>
                )}
                {errors?.length ? <FieldErrors errors={errors} /> : null}
                {!!available.length && (
                    <Table
                        density="compact"
                        className={`${choiceTable} table-fixed`}
                    >
                        <caption className="sr-only">Weapon profiles</caption>
                        <thead>
                            <tr className="[&_th]:py-2">
                                <th scope="col">Profile</th>
                                <th scope="col">Changes</th>
                                <th
                                    scope="col"
                                    className="hidden sm:table-cell"
                                >
                                    Current traits
                                </th>
                            </tr>
                        </thead>
                        {available.map(([key, group]) => {
                            const weapon =
                                group[0].fighter + " · " + group[0].weapon;
                            return (
                                <tbody key={key}>
                                    <tr className="bg-ink-50 dark:bg-ink-800">
                                        <th
                                            scope="rowgroup"
                                            colSpan={2}
                                            className="py-1.5"
                                        >
                                            {weapon}
                                        </th>
                                    </tr>
                                    {group.map((row) => (
                                        <tr
                                            key={row.value}
                                            className={choiceRadioRow}
                                        >
                                            <th
                                                scope="row"
                                                className={choiceRadioCell}
                                            >
                                                <RadioOption
                                                    name="selection"
                                                    value={row.value}
                                                    label={
                                                        <>
                                                            {row.profile}
                                                            <span className="sr-only">
                                                                {" "}
                                                                · {weapon}
                                                            </span>
                                                        </>
                                                    }
                                                    checked={
                                                        value === row.value
                                                    }
                                                    disabled={frozen}
                                                    onChange={() =>
                                                        onChange(row.value)
                                                    }
                                                />
                                                {row.traits && (
                                                    <Text
                                                        as="span"
                                                        variant="caption"
                                                        className="block pb-2 pl-7 sm:hidden"
                                                    >
                                                        <span className="sr-only">
                                                            Current traits:{" "}
                                                        </span>
                                                        {row.traits}
                                                    </Text>
                                                )}
                                            </th>
                                            <td>
                                                {[
                                                    ...row.stat_changes.map(
                                                        (line) =>
                                                            line.label +
                                                            " " +
                                                            line.value,
                                                    ),
                                                    ...row.trait_changes.map(
                                                        (name) => "+ " + name,
                                                    ),
                                                ].join(" · ") || "—"}
                                            </td>
                                            <td className="hidden sm:table-cell">
                                                {row.traits || "—"}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            );
                        })}
                    </Table>
                )}
                {!!unavailable.length && (
                    <details className="border-t border-box-border pt-3">
                        <summary className="cursor-pointer">
                            <Text as="span" variant="supporting">
                                Unavailable weapons ({unavailable.length})
                            </Text>
                        </summary>
                        <Stack as="ul" spacing="tight">
                            {unavailable.map(([key, [row]]) => (
                                <li key={key}>
                                    <ActionText>
                                        {row.fighter} · {row.weapon} ·{" "}
                                        {row.reason}
                                    </ActionText>
                                </li>
                            ))}
                        </Stack>
                    </details>
                )}
                {!rows.length && (
                    <ActionText>
                        No equipped weapons match this action.
                    </ActionText>
                )}
                {!!rows.length && !visible.length && (
                    <ActionText>No weapons match this filter.</ActionText>
                )}
                {!!rows.length && rows.every((row) => row.reason) && (
                    <ActionText>
                        All matching weapons are unavailable.
                    </ActionText>
                )}
            </Stack>
        </FormSection>
    );
}

function FighterChoices({
    choices,
    deliberate = false,
    value,
    name,
    legend,
    frozen,
    errors,
    onChange,
}: {
    choices: FighterChoice[];
    deliberate?: boolean;
    value: string;
    name: string;
    legend: string;
    frozen: boolean;
    errors?: string[];
    onChange: (value: string) => void;
}) {
    return (
        <RadioCards legend={legend} errors={errors}>
            {choices.map((choice) => (
                <RadioCard
                    key={choice.value}
                    name={name}
                    value={choice.value}
                    label={choice.label}
                    description={choice.profile}
                    details={
                        choice.details.length
                            ? choice.details.map((line, index) => (
                                  <span className="block" key={index}>
                                      {line}
                                  </span>
                              ))
                            : undefined
                    }
                    checked={
                        (!deliberate && choices.length === 1) ||
                        value === choice.value
                    }
                    disabled={frozen}
                    onChange={() => onChange(choice.value)}
                />
            ))}
        </RadioCards>
    );
}

function MedicalOptions({
    settings,
    choices,
    values,
    change,
    errors,
    frozen,
}: {
    settings: NonNullable<Facts["medicalOptions"]>;
    choices: FighterChoice[];
    values: Record<string, string>;
    change: (key: string, value: string) => void;
    errors: Record<string, string[]>;
    frozen: boolean;
}) {
    const quantity = Number(values.units || 0);
    const units = Number.isSafeInteger(quantity) && quantity > 0 ? quantity : 0;
    const suppliers = new Set(
        (values.suppliers || "").split(",").filter(Boolean),
    );
    const extras = units * settings.supplyPrice;
    const saving = Math.min(extras, suppliers.size * settings.supplyDiscount);
    const discount = Math.min(
        settings.discount,
        settings.basePrice + extras - saving,
    );
    const declined = values.plan === "decline";
    const total = declined
        ? 0
        : settings.basePrice + extras - saving - discount;
    const priceLine = (label: string, value: string, sub = "") => ({
        label,
        value,
        sub,
        strong: false,
        ruled: false,
    });
    const prices = declined
        ? []
        : [
              priceLine("Treatment", `${settings.basePrice}¢`),
              ...(units > 0
                  ? [
                        priceLine(
                            `+${units} to the roll`,
                            `${extras}¢`,
                            units > 1
                                ? `${units} × ${settings.supplyPrice}¢`
                                : "",
                        ),
                    ]
                  : []),
              ...(saving
                  ? [
                        priceLine(
                            "Supplier savings",
                            `−${saving}¢`,
                            settings.suppliers
                                .filter((row) => suppliers.has(row.key))
                                .map((row) => row.label)
                                .join(", "),
                        ),
                    ]
                  : []),
              ...(discount
                  ? [
                        priceLine(
                            settings.discountSource || "Treatment discount",
                            `−${discount}¢`,
                        ),
                    ]
                  : []),
          ];
    return (
        <>
            <FormSection title="Treatment decisions" boxed>
                <Stack spacing="compact">
                    <FighterChoices
                        choices={choices}
                        value={values.selection || ""}
                        name="selection"
                        legend="Fighter to treat"
                        errors={errors.selection}
                        frozen={frozen}
                        onChange={(value) => change("selection", value)}
                    />
                    <Field
                        label="Treatment decision"
                        htmlFor="care-plan"
                        errors={errors.plan}
                    >
                        <NativeSelect
                            id="care-plan"
                            name="plan"
                            disabled={frozen}
                            value={values.plan || "treat"}
                            onChange={(e) => change("plan", e.target.value)}
                        >
                            <option value="treat">Pay for treatment</option>
                            <option value="decline">Decline treatment</option>
                        </NativeSelect>
                    </Field>
                    {values.plan === "decline" ? (
                        <Alert tone="warning">
                            The fighter will die without a roll. You will review
                            this before confirming.
                        </Alert>
                    ) : (
                        <>
                            <Field
                                label="I’ll Use the Good Stuff!"
                                htmlFor="care-bonus"
                                errors={errors.units}
                                description={`Each extra ${settings.supplyPrice}¢ adds +1 to the treatment roll.`}
                            >
                                <input
                                    type="hidden"
                                    name="units"
                                    value={units}
                                />
                                <div className="flex max-w-88 items-center justify-between gap-2">
                                    <Button
                                        disabled={frozen || !units}
                                        aria-label={`Spend ${settings.supplyPrice}¢ less on supplies`}
                                        onClick={() =>
                                            change("units", String(units - 1))
                                        }
                                    >
                                        −{settings.supplyPrice}¢
                                    </Button>
                                    <output id="care-bonus">
                                        <Text as="span" variant="strong">
                                            {units
                                                ? `+${units} to the roll`
                                                : "No bonus"}
                                        </Text>
                                    </output>
                                    <Button
                                        disabled={frozen}
                                        aria-label={`Spend ${settings.supplyPrice}¢ more on supplies`}
                                        onClick={() =>
                                            change("units", String(units + 1))
                                        }
                                    >
                                        +{settings.supplyPrice}¢
                                    </Button>
                                </div>
                            </Field>
                            {settings.suppliers.length > 0 && (
                                <>
                                    <input
                                        type="hidden"
                                        name="suppliers"
                                        value={values.suppliers || ""}
                                    />
                                    {settings.suppliers.map((row) => (
                                        <CheckboxCard
                                            key={row.key}
                                            wrap
                                            label={row.label}
                                            description={`Save up to ${settings.supplyDiscount}¢ on extra supplies.`}
                                            checked={suppliers.has(row.key)}
                                            disabled={
                                                frozen ||
                                                !extras ||
                                                (!suppliers.has(row.key) &&
                                                    saving >= extras)
                                            }
                                            onCheckedChange={(checked) => {
                                                const next = new Set(suppliers);
                                                if (checked) next.add(row.key);
                                                else next.delete(row.key);
                                                change(
                                                    "suppliers",
                                                    Array.from(next).join(","),
                                                );
                                            }}
                                        />
                                    ))}
                                </>
                            )}
                            <FieldErrors errors={errors.suppliers || []} />
                        </>
                    )}
                </Stack>
            </FormSection>
            <FormSection title="Treatment price" boxed>
                <LiveRegion>
                    <Tally
                        facts={[
                            ...(prices.length > 1 ? prices : []),
                            {
                                ...priceLine("Total due", `${total}¢`),
                                ruled: prices.length > 1,
                                strong: true,
                            },
                        ]}
                    />
                </LiveRegion>
                {settings.balance !== null && total > settings.balance && (
                    <Alert tone="warning">
                        The stash holds {settings.balance}¢. Reduce the
                        supplies, add credits to the stash, or decline
                        treatment.
                    </Alert>
                )}
            </FormSection>
            <FormSection title="If the fighter dies" boxed>
                <Field
                    label="Equipment"
                    htmlFor="care-kit"
                    errors={errors.kit}
                    description="The gang can reuse stashed items. Lost items leave the gang permanently."
                >
                    <NativeSelect
                        id="care-kit"
                        name="kit"
                        disabled={frozen}
                        value={values.kit || "keep"}
                        onChange={(e) => change("kit", e.target.value)}
                    >
                        <option value="keep">Keep equipment on the card</option>
                        <option value="stash">
                            Move eligible items to the stash
                        </option>
                        <option value="lost">
                            Lose eligible items permanently
                        </option>
                    </NativeSelect>
                </Field>
            </FormSection>
        </>
    );
}

function savedFacts(value: unknown): value is SavedFacts {
    if (!value || typeof value !== "object" || Array.isArray(value))
        return false;
    const facts = value as Record<string, unknown>;
    const award = facts.counterAward as
        Record<string, unknown> | null | undefined;
    const attempt = facts.skill_attempt as
        Record<string, unknown> | null | undefined;
    return (
        ["action", "record", "state", "outcome", "selection"].every(
            (name) => typeof facts[name] === "string",
        ) &&
        (facts.revision === null || typeof facts.revision === "number") &&
        (award == null ||
            (typeof award.name === "string" &&
                !!award.name &&
                typeof award.amount === "number" &&
                Number.isSafeInteger(award.amount) &&
                award.amount > 0)) &&
        (attempt == null ||
            (typeof attempt.roll === "number" &&
                typeof attempt.is_available === "boolean" &&
                (attempt.result_name === null ||
                    typeof attempt.result_name === "string"))) &&
        Array.isArray(facts.rolls) &&
        facts.rolls.every(
            (roll) =>
                roll &&
                typeof roll === "object" &&
                typeof roll.roll === "number" &&
                typeof roll.dice === "string",
        )
    );
}

function draftValues(props: ActionWorkflowProps): {
    values: Values;
    conflict: boolean;
} {
    try {
        const retained = new URLSearchParams(
            sessionStorage.getItem(props.recoveryKey) || "",
        );
        if (retained.get("__workflow_rejected") === "1") {
            const key = retained.get("draft_key");
            // Known rejected drafts follow their exact stage. Unknown commands
            // stay global so opening another stage cannot bypass the retry.
            if (
                key &&
                (key !== props.draftKey ||
                    retained.get("revision") !== props.values.revision)
            ) {
                retained.delete("__workflow_rejected");
                sessionStorage.setItem(
                    key,
                    JSON.stringify({
                        revision: retained.get("revision"),
                        values: Object.fromEntries(retained),
                        summary: retained.get("submitted_summary"),
                    }),
                );
                sessionStorage.removeItem(props.recoveryKey);
            } else if (key === props.draftKey) {
                // A known rejection has no outstanding command. Reconfirm the
                // current payment facts with the newly issued review and key.
                for (const name of ["review", "command_key"])
                    if (name in props.values)
                        retained.set(name, props.values[name]);
                sessionStorage.setItem(props.recoveryKey, retained.toString());
            }
        }
        const draft = JSON.parse(
            sessionStorage.getItem(props.draftKey) || "null",
        );
        if (draft && typeof draft.values === "object") {
            const values = {
                ...props.values,
                ...Object.fromEntries(
                    Object.entries(draft.values as Values).filter(
                        ([name, value]) =>
                            props.fields.includes(name) &&
                            typeof value === "string",
                    ),
                ),
            };
            const conflict = draft.revision !== props.values.revision;
            if (!conflict) {
                values.command_key = props.values.command_key;
                if ("review" in props.values)
                    values.review = props.values.review;
            }
            if (conflict) {
                values.revision = String(draft.revision ?? "");
                values.submitted_summary =
                    typeof draft.summary === "string"
                        ? draft.summary
                        : "An earlier draft belongs to an older version of this flow.";
            }
            return { values, conflict };
        }
    } catch {
        /* A page can still be used when passive draft storage is unavailable. */
    }
    return {
        values: props.facts.diceEntry
            ? {
                  ...props.values,
                  table_dice: props.values.table_dice || preferredDice(),
              }
            : props.values,
        conflict: false,
    };
}

function RollControls({
    props,
    values,
    errors,
    frozen,
    change,
}: {
    props: Roll;
    values: Values;
    errors: FormErrors;
    frozen: boolean;
    change: (name: string, value: string) => void;
}) {
    const id = useId();
    const carried = props.choices?.options.find(
        (option) => option.value === values.skill_set_id,
    )?.carried;
    return (
        <Stack spacing="generous">
            {props.choices && (
                <RadioCards
                    legend={props.choices.legend}
                    min="min(100%, 18rem)"
                    errors={errors.skill_set_id || []}
                >
                    {props.choices.options.map((option) => (
                        <RadioCard
                            key={option.value}
                            name="skill_set_id"
                            value={option.value}
                            label={option.label}
                            checked={values.skill_set_id === option.value}
                            disabled={frozen}
                            onChange={() =>
                                change("skill_set_id", option.value)
                            }
                        />
                    ))}
                </RadioCards>
            )}
            {props.previousRoll !== null && (
                <ActionText tone="note">
                    Recorded roll: {props.previousRoll}. Earlier rolls stay in
                    the history if you change it.
                </ActionText>
            )}
            {carried ? (
                <ActionText tone="note">{carried}</ActionText>
            ) : (
                <>
                    <RadioCards
                        legend={`Roll ${props.dice}`}
                        min="min(100%, 18rem)"
                        errors={errors.roll_mode || []}
                    >
                        <RadioCard
                            name="roll_mode"
                            value="roll"
                            label="Roll in Gyrinx"
                            checked={values.roll_mode === "roll"}
                            disabled={frozen}
                            onChange={() => change("roll_mode", "roll")}
                        />
                        <RadioCard
                            name="roll_mode"
                            value="record"
                            label="Record my roll"
                            checked={values.roll_mode === "record"}
                            disabled={frozen}
                            onChange={() => change("roll_mode", "record")}
                        >
                            <Field
                                label={props.totalLabel}
                                htmlFor={id}
                                description={props.totalHelp}
                                errors={errors.rolled || []}
                            >
                                <Input
                                    id={id}
                                    name="rolled"
                                    type="number"
                                    min={props.minimum}
                                    max={props.maximum}
                                    inputMode="numeric"
                                    disabled={
                                        frozen || values.roll_mode !== "record"
                                    }
                                    required={values.roll_mode === "record"}
                                    value={values.rolled || ""}
                                    onChange={(event) =>
                                        change("rolled", event.target.value)
                                    }
                                />
                            </Field>
                        </RadioCard>
                    </RadioCards>
                </>
            )}
        </Stack>
    );
}

function readable(
    props: ActionWorkflowProps,
    values: Values,
    decline: boolean,
) {
    const f = props.facts;
    const parts: string[] = [];
    if (f.diceEntry && values.table_dice)
        parts.push(
            "Rolled at the table: " +
                readDice(values.table_dice)
                    .map((row) => row.join(", "))
                    .join(" / "),
        );
    if (decline) parts.push("Keep current rank and roll 2D6");
    const outcome = f.outcomes.find((row) => row.key === values.outcome);
    if (f.effectSelection)
        parts.push(
            ...f.effectSelection.choices
                .filter((row) =>
                    (values.selection || "").split(",").includes(row.key),
                )
                .map((row) =>
                    row.patientName
                        ? `${row.patientName}: ${row.label}`
                        : row.label,
                ),
        );
    const item = f.items.find((row) => row.key === values.selection);
    const advancement = f.advancements.find(
        (row) => row.key === values.pickable_id,
    );
    const skill = f.skillGroups
        .flatMap((group) => group.skills)
        .find((row) => row.key === values.skill_id);
    const roll = f.roll || f.skillRoll;
    const category = roll?.choices?.options.find(
        (row) => row.value === values.skill_set_id,
    );
    const table = f.tacticTables?.find((row) => row.value === values.selection);
    const profile = f.weaponProfiles?.find(
        (row) => row.value === values.selection,
    );
    if (profile)
        parts.push(
            [profile.fighter, profile.weapon, profile.profile].join(" · "),
        );
    if (table) parts.push(table.label);
    if (outcome) parts.push(outcome.name);
    if (item) parts.push(`${item.name}: ${item.tier}`);
    if (advancement) parts.push(advancement.name);
    if (skill) parts.push(skill.name);
    if (f.skill_resolved && f.skill_selected) parts.push(f.skill_selected);
    if (category) parts.push(category.label);
    if (roll && !decline)
        parts.push(
            category?.carried ||
                (values.roll_mode === "record"
                    ? `Record ${values.rolled} on ${roll.dice}`
                    : `Roll ${roll.dice} in Gyrinx`),
        );
    if (f.reviewChoice) {
        const { option, helper, applied, boon } = rollInputs(
            f.reviewChoice,
            values,
        );
        if (boon) parts.push(boon.label);
        if (option) parts.push(option.label);
        if (helper) parts.push(helper.label);
        for (const modifier of applied) parts.push(modifier.label);
        parts.push(
            f.reviewChoice.title,
            ...(f.reviewChoice.details || []),
            f.reviewChoice.description,
        );
        for (const payment of f.payments || [])
            for (const fact of payment)
                if (fact.sub)
                    parts.push(`${fact.label}: ${fact.value} (${fact.sub})`);
    }
    if (f.fittings)
        parts.push(...fittingSummary(f.fittings, values.selection || ""));
    if (f.stage === "review") {
        for (const line of f.receipt)
            parts.push(`${line.label}: ${line.value}`);
    }
    if (f.selection_summary) parts.push(f.selection_summary);
    if (!parts.length && f.submit_label) parts.push(f.submit_label);
    return parts.filter(Boolean).join("\n");
}

type RollReview = NonNullable<ActionFactsData["reviewChoice"]>;
function rollInputs(review: RollReview, values: Values) {
    const { choice, previous } = review;
    const pick = <T extends { value: string; label: string }>(
        options: T[] = [],
        value: string,
    ) =>
        options.length === 1
            ? options[0]
            : options.find((o) => o.value === value);
    const matched = choice?.matched;
    const option = pick(
        choice?.options,
        choice?.fixed && matched
            ? matched.value
            : values.roll_choice || matched?.value || "",
    );
    const current = choice?.options.find((o) => o.value === choice.current);
    const helper = pick(previous?.options, values.roll_participant);
    function comparison(value?: string) {
        if (choice?.fixed && matched) {
            const active = values.roll_status
                ? values.roll_status === "yes"
                : choice.current === matched.value;
            return active ? "same" : null;
        }
        if (!choice?.current || !value) return null;
        return value === choice.current ? "same" : "different";
    }
    const selected = new Set(
        (values.roll_modifiers || "").split(",").filter(Boolean),
    );
    const applied = (review.modifiers || []).filter((m, i) =>
        m.source
            ? m.source === comparison(option?.value)
            : selected.has(String(i)),
    );
    const boon = pick(review.boon?.options, values.roll_boon);
    return {
        option,
        current,
        matched,
        helper,
        selected,
        applied,
        comparison,
        boon,
    };
}

function signed(amount: number) {
    return amount > 0 ? "+" + amount : String(amount);
}

function rollFacts(f: Facts, values: Values): Facts {
    const review = f.reviewChoice;
    if (f.stage !== "review" || !review?.modifiers) return f;
    const { option, current, helper, applied, boon } = rollInputs(
        review,
        values,
    );
    if (review.boon && !review.dice) {
        const own = review.boon.source === "own";
        const asset = boon?.assets[0];
        return {
            ...f,
            reviewChoice: {
                ...review,
                title: boon?.label || "Extra boon",
                details: !boon
                    ? [
                          own
                              ? "Choose a holding to preview its boon."
                              : "Choose an opponent to see their holdings.",
                      ]
                    : !own
                      ? ["Gain the boons of one random holding."]
                      : asset?.manual.length
                        ? asset.manual
                        : asset?.credits
                          ? []
                          : ["No credits. Resolve the boon manually."],
                calculation:
                    own && asset?.credits
                        ? [
                              {
                                  label: asset.name,
                                  value: signed(asset.credits) + "¢",
                                  strong: true,
                                  ruled: false,
                                  sub: "Extra income",
                              },
                          ]
                        : undefined,
            },
        };
    }
    const { choice } = review;
    function gangChange(effect?: string) {
        if (!choice) return [];
        const { label } = choice;
        if (effect === "clear")
            return [
                current
                    ? `Lose ${label} (${current.label})`
                    : `No change to ${label}`,
            ];
        if (effect === "set") {
            if (!current)
                return [
                    option
                        ? `Gain ${label} (${option.label})`
                        : `Gain ${label}`,
                ];
            if (!option) return [`Keep or change ${label}`];
            if (option.value !== current.value)
                return [`${label}: ${current.label} → ${option.label}`];
        }
        return [
            current
                ? `Keep ${label} (${current.label})`
                : `No change to ${label}`,
        ];
    }
    const total = applied.reduce((sum, m) => sum + m.amount, 0);
    const dice = review.dice;
    const groups = review.groups?.map((group) => ({
        ...group,
        items: [
            ...gangChange(group.gangEffect),
            ...(group.items || []).map((text, index) => {
                if (group.participantItems?.includes(index))
                    return (
                        (helper?.label || "The participant") + " will " + text
                    );
                return text;
            }),
            ...(group.replacement
                ? [
                      group.replacement +
                          " replaces " +
                          (helper?.label || "the participant") +
                          " for free.",
                  ]
                : []),
        ],
    }));
    const calculation =
        dice && review.modifiers.length
            ? [
                  ...applied.map((m) => ({
                      label: m.label,
                      sub:
                          m.source && current && choice && !choice.fixed
                              ? `Current ${choice.label}: ${current.label}`
                              : "",
                      value: signed(m.amount),
                      strong: false,
                      ruled: false,
                  })),
                  {
                      label: "Roll",
                      value: total
                          ? dice + (total > 0 ? " + " : " − ") + Math.abs(total)
                          : dice,
                      sub: "",
                      strong: true,
                      ruled: applied.length > 0,
                  },
              ]
            : undefined;
    return { ...f, reviewChoice: { ...review, groups, calculation } };
}

function RollChoices({
    review,
    values,
    change,
    frozen,
}: {
    review: RollReview;
    values: Values;
    change: (name: string, value: string) => void;
    frozen: boolean;
}) {
    const { choice, previous, modifiers = [] } = review;
    const { option, matched, current, helper, selected, comparison, boon } =
        rollInputs(review, values);
    const matchedBonus = modifiers.reduce(
        (sum, m) => (m.source === "same" ? sum + m.amount : sum),
        0,
    );
    const hasManual = modifiers.some((m) => !m.source);
    const [choosing, setChoosing] = useState(false);
    const [showOthers, setShowOthers] = useState(false);
    const opponents =
        review.boon?.source === "opponent" ? review.boon.options : [];
    const fought = opponents.filter((row) => !row.unrecorded);
    const otherCount = opponents.length - fought.length;
    const expanded = showOthers || !!boon?.unrecorded || !fought.length;
    const suggested = matched || (choice?.options.length === 1 ? option : null);
    const exception = matched && option && matched.value !== option.value;
    const showOptions = !matched || choosing || exception || !option;
    const replacements = review.groups?.flatMap((group) =>
        group.replacement ? [group.replacement] : [],
    );
    const rewards = review.groups?.flatMap((group) =>
        (group.items || []).filter((_, i) =>
            group.participantItems?.includes(i),
        ),
    );
    return (
        <FormSection
            boxed
            title={
                review.boon
                    ? review.boon.source === "own"
                        ? `Choose your ${review.boon.label.toLowerCase()}`
                        : "Choose an opponent"
                    : "Before rolling"
            }
        >
            {review.boon && (
                <>
                    {review.boon.guidance && (
                        <Text variant="body">{review.boon.guidance}</Text>
                    )}
                    {otherCount > 0 && !fought.length && (
                        <Text variant="supporting">
                            No battles with these gangs were recorded this
                            cycle.
                        </Text>
                    )}
                    {review.boon.options.length === 0 ? (
                        <Alert tone="warning">
                            {review.boon.source === "own"
                                ? "Your gang has no matching holdings."
                                : "No other gang has a matching holding."}{" "}
                            Check campaign assets with the arbitrator.
                        </Alert>
                    ) : (
                        <RadioCards
                            legend={
                                review.boon.source === "own"
                                    ? review.boon.label
                                    : expanded
                                      ? "Campaign gangs"
                                      : "Opponents fought this cycle"
                            }
                            min="min(100%, 18rem)"
                        >
                            {(expanded ? review.boon.options : fought).map(
                                (row) => (
                                    <RadioCard
                                        key={row.value}
                                        name="roll_boon"
                                        label={row.label}
                                        value={row.value}
                                        checked={row.value === boon?.value}
                                        disabled={frozen}
                                        description={
                                            review.boon?.source === "opponent"
                                                ? row.unrecorded
                                                    ? "No battle recorded"
                                                    : "Fought this cycle"
                                                : row.last
                                                  ? "Last collected"
                                                  : ""
                                        }
                                        details={
                                            <Stack spacing="tight">
                                                {row.assets.map((a) => (
                                                    <Text
                                                        key={a.id}
                                                        variant="supporting"
                                                    >
                                                        {review.boon?.source ===
                                                        "opponent"
                                                            ? a.name + ": "
                                                            : a.name !==
                                                                a.catalogue
                                                              ? a.catalogue +
                                                                ": "
                                                              : ""}
                                                        {a.credits
                                                            ? a.credits +
                                                              "¢ income"
                                                            : a.manual.length
                                                              ? a.manual.join(
                                                                    " ",
                                                                )
                                                              : "Resolve manually"}
                                                        {a.credits > 0 &&
                                                            a.manual.length >
                                                                0 && (
                                                                <span className="block">
                                                                    {a.manual.join(
                                                                        " ",
                                                                    )}
                                                                </span>
                                                            )}
                                                    </Text>
                                                ))}
                                            </Stack>
                                        }
                                        onChange={() =>
                                            change("roll_boon", row.value)
                                        }
                                    />
                                ),
                            )}
                        </RadioCards>
                    )}
                    {otherCount > 0 &&
                        fought.length > 0 &&
                        !boon?.unrecorded && (
                            <div>
                                <Button
                                    variant="text"
                                    size="sm"
                                    aria-expanded={expanded}
                                    disabled={frozen}
                                    onClick={() => setShowOthers(!expanded)}
                                >
                                    {expanded
                                        ? "Hide other campaign gangs"
                                        : `Show other campaign gangs (${otherCount})`}
                                </Button>
                            </div>
                        )}
                    {boon?.unrecorded && (
                        <>
                            <Alert tone="warning">
                                No battle with {boon.label} is recorded this
                                cycle.
                            </Alert>
                            <input
                                type="hidden"
                                name="roll_override"
                                value={values.roll_override || ""}
                            />
                            <CheckboxCard
                                label="Continue anyway"
                                checked={values.roll_override === boon.value}
                                disabled={frozen}
                                onCheckedChange={(checked) =>
                                    change(
                                        "roll_override",
                                        checked ? boon.value : "",
                                    )
                                }
                            />
                        </>
                    )}
                </>
            )}

            {choice?.reminder && (
                <Alert tone="warning">{choice.reminder}</Alert>
            )}
            {choice?.fixed && matched && (
                <Stack spacing="tight">
                    <Tally
                        facts={[
                            {
                                label: choice.slotLabel || "For this roll",
                                value: matched.label,
                                sub: "",
                                strong: true,
                                ruled: false,
                            },
                        ]}
                    />
                    <input
                        type="hidden"
                        name="roll_status"
                        value={comparison(option?.value) ? "yes" : "no"}
                    />
                    {current && current.value !== matched.value && (
                        <Alert tone="warning">
                            The gang records {choice.label} for {current.label}.
                            Check the gang before rolling.
                        </Alert>
                    )}
                    <CheckboxCard
                        wrap
                        meta={matchedBonus ? signed(matchedBonus) : undefined}
                        label={"Has " + choice.label}
                        checked={!!comparison(option?.value)}
                        disabled={frozen}
                        onCheckedChange={(checked) =>
                            change("roll_status", checked ? "yes" : "no")
                        }
                    />
                    <Text variant="supporting">
                        Changing this affects the roll only. The result updates
                        the gang as usual.
                    </Text>
                </Stack>
            )}
            {choice && !choice.fixed && suggested && (
                <Stack spacing="tight">
                    <Tally
                        facts={[
                            {
                                label:
                                    (matched && choice.slotLabel) ||
                                    "For this roll",
                                value: suggested.label,
                                sub:
                                    option &&
                                    option.label !== suggested.label &&
                                    !showOptions
                                        ? `For this roll: ${option.label}`
                                        : "",
                                strong: true,
                                ruled: false,
                            },
                            {
                                label: "Current " + choice.label,
                                value: current?.label || "None",
                                sub: "",
                                strong: false,
                                ruled: false,
                            },
                        ]}
                    />
                    {matched && choice.options.length > 1 && (
                        <div>
                            <Button
                                variant="text"
                                size="sm"
                                aria-expanded={showOptions}
                                disabled={frozen}
                                onClick={() => {
                                    if (showOptions)
                                        change("roll_choice", matched.value);
                                    setChoosing(!showOptions);
                                }}
                            >
                                {showOptions
                                    ? `Use ${matched.label}`
                                    : "Change for this roll"}
                            </Button>
                        </div>
                    )}
                </Stack>
            )}
            {choice && (!showOptions || choice.options.length === 1) && (
                <input
                    type="hidden"
                    name="roll_choice"
                    value={option?.value || ""}
                />
            )}
            {choice && choice.options.length > 1 && showOptions && (
                <RadioCards
                    legend={
                        matched
                            ? "For this roll"
                            : choice.slotLabel || choice.label
                    }
                    min={
                        [2, 4].includes(choice.options.length)
                            ? "min(100%, 16rem)"
                            : "min(100%, 14rem)"
                    }
                    description={
                        matched
                            ? ""
                            : `Current ${choice.label}: ${current?.label || "None"}`
                    }
                >
                    {choice.options.map((o) => (
                        <RadioCard
                            key={o.value}
                            name="roll_choice"
                            description={modifiers
                                .filter((m) => m.source === comparison(o.value))
                                .map(
                                    (m) =>
                                        m.label + " (" + signed(m.amount) + ")",
                                )
                                .join(", ")}
                            value={o.value}
                            label={o.label}
                            flair={
                                o.value === choice.current && (
                                    <Badge color="ink">
                                        {choice.slotLabel
                                            ? choice.label
                                            : "Current"}
                                    </Badge>
                                )
                            }
                            checked={o.value === option?.value}
                            disabled={frozen}
                            onChange={() => change("roll_choice", o.value)}
                        />
                    ))}
                </RadioCards>
            )}
            {choice && exception && (
                <Alert tone="warning" dismissible={false}>
                    {option.label} differs from your gang’s {choice.slotLabel} (
                    {matched.label}).
                </Alert>
            )}
            {previous &&
                (previous.options.length > 1 ? (
                    <RadioCards
                        legend="Choose a participant"
                        description={
                            "These fighters completed " +
                            previous.label +
                            " this cycle."
                        }
                    >
                        {previous.options.map((o) => (
                            <RadioCard
                                key={o.value}
                                name="roll_participant"
                                value={o.value}
                                label={o.label}
                                checked={helper?.value === o.value}
                                disabled={frozen}
                                onChange={() =>
                                    change("roll_participant", o.value)
                                }
                            />
                        ))}
                    </RadioCards>
                ) : (
                    <Text variant="body">
                        <Text as="span" variant="strong">
                            {helper?.label || "No other fighter"}
                        </Text>{" "}
                        completed {previous.label} this cycle.
                    </Text>
                ))}
            {!!replacements?.length && (
                <Alert tone="warning" dismissible={false}>
                    {helper?.label || "The chosen fighter"} could{" "}
                    {rewards?.length === 1 && <>{rewards[0]} or </>}
                    be replaced by{" "}
                    {Array.from(new Set(replacements)).join(" or ")}.{" "}
                    <HelpPopover
                        label="What happens to equipment and XP?"
                        inline
                    >
                        Paid equipment moves to the stash. The new fighter
                        starts without{" "}
                        {helper
                            ? `${helper.label}’s`
                            : "the previous fighter’s"}{" "}
                        XP or advancements.
                    </HelpPopover>
                </Alert>
            )}
            {hasManual && (
                <Stack spacing="tight">
                    <SectionHeading level={3} variant="emphasis">
                        Which conditions apply?
                    </SectionHeading>
                    <input
                        type="hidden"
                        name="roll_modifiers"
                        value={values.roll_modifiers || ""}
                    />
                    <div className="grid gap-2 sm:grid-cols-2">
                        {modifiers.map((m, i) => {
                            if (m.source) return null;
                            const key = String(i);
                            return (
                                <CheckboxCard
                                    key={key}
                                    wrap
                                    label={m.label}
                                    meta={signed(m.amount)}
                                    checked={selected.has(key)}
                                    disabled={frozen}
                                    onCheckedChange={(checked) => {
                                        const next = new Set(selected);
                                        if (checked) next.add(key);
                                        else next.delete(key);
                                        change(
                                            "roll_modifiers",
                                            Array.from(next).join(","),
                                        );
                                    }}
                                />
                            );
                        })}
                    </div>
                </Stack>
            )}
        </FormSection>
    );
}

export function ActionWorkflow(props: ActionWorkflowProps) {
    const f = props.facts;
    const WeaponChoices = f.wholeWeapons ? OwnedWeaponChoices : WeaponProfiles;

    const formRef = useRef<HTMLFormElement>(null);
    const submittedDraft = useRef(props.draftKey);
    const [initial] = useState(() => draftValues(props));
    const [reviewHref, setReviewHref] = useState(f.resume_href || props.action);
    const [busyControl, setBusyControl] = useState<string | null>(null);
    const [acknowledged, setAcknowledged] = useState<{
        nextUrl: string;
        facts: SavedFacts;
    } | null>(null);
    const navigate =
        props.onNavigate || ((href: string) => window.location.assign(href));
    const workflow = useWorkflowForm({
        values: initial.values,
        errors: props.errors,
        initialConflict: props.initialConflict || initial.conflict,
        commandHref: props.commandHref,
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        optionalRecoveryFields: Object.keys(initial.values).filter(
            (name) => !metadata.includes(name),
        ),
        onNavigate: navigate,
        onPending: props.dialog?.onPending,
        onComplete: () => undefined,
        interpret(status, data) {
            if (
                status === 200 &&
                data.saved === true &&
                typeof data.nextUrl === "string" &&
                savedFacts(data.facts)
            ) {
                try {
                    if (submittedDraft.current.startsWith(props.draftScope))
                        sessionStorage.removeItem(submittedDraft.current);
                } catch {
                    /* Confirmed command recovery is cleared by the controller. */
                }
                if (data.replayed === true) {
                    setAcknowledged({
                        nextUrl:
                            typeof data.reviewUrl === "string" && data.reviewUrl
                                ? data.reviewUrl
                                : data.nextUrl,
                        facts: data.facts,
                    });
                    return { kind: "completed" };
                }
                if (props.dialog) {
                    props.dialog.saved(
                        data.nextUrl,
                        data.facts,
                        Array.isArray(data.notices)
                            ? data.notices.flatMap((notice) =>
                                  typeof notice?.text === "string"
                                      ? [notice.text]
                                      : [],
                              )
                            : [],
                    );
                    return { kind: "completed" };
                }
                return { kind: "saved", nextUrl: data.nextUrl };
            }
            if (status === 409 && fieldErrors(data.errors)) {
                if (
                    data.code === "revision_conflict" ||
                    data.code === "unavailable"
                ) {
                    if (typeof data.reviewUrl === "string" && data.reviewUrl)
                        setReviewHref(data.reviewUrl);
                    return { kind: "conflict", errors: data.errors };
                }
                return { kind: "invalid", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const { values, errors, frozen } = workflow;
    const checkedKeys = new Set((values.selection || "").split(","));
    const rollReview = f.stage === "review" ? f.reviewChoice : null;
    const inputs = rollReview && rollInputs(rollReview, values);
    const manual = f.diceEntry && values.table_dice ? f.diceEntry : null;
    const plan = f.diceEntry
        ? rollPlan(
              f.diceEntry,
              values.table_dice,
              inputs?.applied.reduce((sum, m) => sum + m.amount, 0),
              !!inputs?.helper,
          )
        : null;
    const missingChoice =
        (manual && !plan?.complete) ||
        (f.stage === "choose" &&
            f.requireTargetSelection &&
            !values.selection) ||
        (rollReview?.boon &&
            (!inputs?.boon ||
                (inputs.boon.unrecorded &&
                    values.roll_override !== inputs.boon.value))) ||
        (rollReview?.choice && !inputs?.option) ||
        (rollReview?.previous?.options.length && !inputs?.helper);
    const effects = f.effectSelection;
    const patients = effects?.patients || [];
    const savedPatient = effects?.choices.find((row) =>
        checkedKeys.has(row.key),
    )?.patient;
    const [chosenPatient, setChosenPatient] = useState(savedPatient || "");
    const patient =
        savedPatient ||
        chosenPatient ||
        (patients.length === 1 ? patients[0].value : "");
    const availableEffects = (effects?.choices || []).filter(
        (row) => !effects?.anotherModel || row.patient === patient,
    );
    const selectedEffects = availableEffects
        .filter((row) => checkedKeys.has(row.key))
        .map((row) => row.key);
    submittedDraft.current = values.draft_key || props.draftKey;
    function change(name: string, value: string) {
        const next = { ...values, [name]: value };
        if (manual && name.startsWith("roll_"))
            next.table_dice = JSON.stringify(
                readDice(values.table_dice).slice(0, 1),
            );
        if (name === "units" && f.medicalOptions?.supplyDiscount) {
            const maximum = Math.max(
                0,
                Math.ceil(
                    ((Number(value) || 0) * f.medicalOptions.supplyPrice) /
                        f.medicalOptions.supplyDiscount,
                ),
            );
            next.suppliers = (next.suppliers || "")
                .split(",")
                .filter(Boolean)
                .slice(0, maximum)
                .join(",");
        }
        workflow.setValues(next);
        try {
            sessionStorage.setItem(
                props.draftKey,
                JSON.stringify({
                    revision: props.values.revision,
                    values: Object.fromEntries(
                        props.fields
                            .filter(
                                (key) =>
                                    key !== "roll_choice" ||
                                    next[key] !==
                                        f.reviewChoice?.choice?.matched?.value,
                            )
                            .map((key) => [key, next[key]]),
                    ),
                    summary: readable(props, next, false),
                }),
            );
        } catch {
            /* Command recovery checks storage before sending. */
        }
    }
    function prepareRecovery() {
        try {
            window.history.replaceState(
                window.history.state,
                "",
                props.recoveryHref,
            );
            return true;
        } catch {
            setStorageNotice(
                "Your browser could not keep this page ready for recovery. Reload the page and try again.",
            );
            return false;
        }
    }
    function cancelDraft() {
        if (frozen || !prepareRecovery()) return;
        const summary = `Cancel ${props.title} for ${props.modelName}`;
        const command = new URLSearchParams(
            metadata.map((name) => [name, values[name] || ""]),
        );
        command.set("target_step", "cancel");
        command.set("submitted_summary", summary);
        workflow.setValues({ ...values, submitted_summary: summary });
        void workflow.submit(command);
    }
    function save(event: FormEvent<HTMLFormElement>) {
        const submitter = (event.nativeEvent as SubmitEvent).submitter;
        const decline = submitter?.getAttribute("data-intent") === "decline";
        setBusyControl(submitter?.getAttribute("data-busy-id") || null);
        if (!workflow.uncertain && !workflow.conflicted) {
            if (!prepareRecovery()) {
                event.preventDefault();
                return;
            }
            // The readable snapshot and exact submitted body must describe the same click.
            flushSync(() =>
                workflow.setValues((current) => ({
                    ...current,
                    submitted_summary: readable(props, current, decline),
                    decline_promotion: decline ? "1" : "",
                })),
            );
        }
        void workflow.save(event);
    }
    const [storageNotice, setStorageNotice] = useState("");
    function review() {
        try {
            if (submittedDraft.current.startsWith(props.draftScope))
                sessionStorage.removeItem(submittedDraft.current);
        } catch {
            setStorageNotice(
                "Your browser could not clear this draft. Check this site’s storage settings, then try again.",
            );
            return;
        }
        workflow.review(reviewHref);
    }
    const leave = (href: string) => navigate(href);
    const link = (
        href: string | undefined,
        label: string,
        variant: ComponentProps<typeof ButtonLink>["variant"] = "ghost",
    ) =>
        href && (
            <ActionFooterLink
                kind={
                    href === f.cancel_href || href === f.undo_href
                        ? "danger"
                        : href === f.back_href
                          ? "back"
                          : undefined
                }
                href={href}
                variant={variant}
                aria-disabled={frozen}
                onClick={(event) => {
                    event.preventDefault();
                    if (!frozen) leave(href);
                }}
            >
                {label}
            </ActionFooterLink>
        );
    const summary = (values.submitted_summary || "")
        .split("\n")
        .filter(
            (line) =>
                line &&
                line !== props.title &&
                line !== props.modelName &&
                ![
                    "Continue",
                    "Confirm",
                    "Review result",
                    "Review selection",
                ].includes(line),
        )
        .join("\n");
    const recovering = workflow.uncertain || workflow.conflicted;
    const recoveryErrors = Object.values(errors).flat();
    const earlierSkillAttempt = acknowledged?.facts.skill_attempt;
    const earlierRoll = earlierSkillAttempt
        ? { roll: earlierSkillAttempt.roll, dice: "D6" }
        : values.target_step !== "skill" &&
            (values.roll_mode || values.decline_promotion)
          ? acknowledged?.facts.rolls.at(-1)
          : undefined;
    const recovery = (
        <>
            {storageNotice && (
                <Alert tone="error" dismissible={false}>
                    {storageNotice}
                </Alert>
            )}
            {!acknowledged && (recovering || workflow.hasErrors) && (
                <div ref={workflow.summary} tabIndex={-1}>
                    <Alert
                        tone={recovering ? "warning" : "error"}
                        dismissible={false}
                    >
                        <Stack spacing="compact">
                            <SectionHeading level={2} variant="strong">
                                {workflow.conflicted
                                    ? "This action has changed"
                                    : workflow.uncertain
                                      ? "Save unconfirmed"
                                      : "The action could not be saved"}
                            </SectionHeading>
                            {workflow.notice ? (
                                <p>{workflow.notice}</p>
                            ) : workflow.conflicted &&
                              !recoveryErrors.length ? (
                                <p>
                                    Your draft is older than the saved action.
                                </p>
                            ) : workflow.uncertain && !workflow.conflicted ? (
                                <p>
                                    The save may have completed. Retry to check.
                                </p>
                            ) : null}
                            {recoveryErrors.length > 0 && (
                                <FieldErrors errors={recoveryErrors} />
                            )}
                            {recovering && summary && (
                                <Stack spacing="tight">
                                    <Text variant="small-label">
                                        {workflow.conflicted
                                            ? "Your draft"
                                            : "Your request"}
                                    </Text>
                                    <Text
                                        variant="body"
                                        className="whitespace-pre-line wrap-anywhere"
                                    >
                                        {summary}
                                    </Text>
                                </Stack>
                            )}
                        </Stack>
                    </Alert>
                </div>
            )}
            {!acknowledged && workflow.hasErrors && !recovering && (
                <FormActions>
                    <Button
                        disabled={workflow.pending}
                        onClick={() =>
                            formRef.current &&
                            workflow.recoverAt(
                                props.recoveryHref,
                                formRef.current,
                            )
                        }
                    >
                        Reload
                    </Button>
                    <Button
                        disabled={workflow.pending}
                        onClick={() =>
                            formRef.current &&
                            workflow.recoverAt(
                                props.signInHref,
                                formRef.current,
                            )
                        }
                    >
                        Sign in again
                    </Button>
                </FormActions>
            )}
            {acknowledged && (
                <div ref={workflow.summary} tabIndex={-1}>
                    <LiveRegion>
                        <Alert tone="success" role="group" dismissible={false}>
                            <SectionHeading level={2} variant="strong">
                                Save confirmed
                            </SectionHeading>
                            {acknowledged.facts.selection && (
                                <p>{acknowledged.facts.selection}</p>
                            )}
                            {earlierSkillAttempt?.result_name &&
                                earlierSkillAttempt.is_available && (
                                    <p>
                                        Recorded result:{" "}
                                        {earlierSkillAttempt.result_name}
                                    </p>
                                )}
                            {earlierRoll && (
                                <p>
                                    Recorded {earlierRoll.dice.toUpperCase()}:{" "}
                                    {earlierRoll.roll}
                                </p>
                            )}
                        </Alert>
                    </LiveRegion>
                </div>
            )}
        </>
    );
    const footer = (
        <FormActions>
            {acknowledged ? (
                <ButtonLink
                    variant="primary"
                    href={acknowledged.nextUrl}
                    onClick={(event) => {
                        event.preventDefault();
                        navigate(acknowledged.nextUrl);
                    }}
                >
                    Open current action
                </ButtonLink>
            ) : workflow.conflicted ? (
                <Button variant="primary" onClick={review}>
                    Open current action
                </Button>
            ) : workflow.uncertain ? (
                <>
                    <Button
                        type="submit"
                        variant="primary"
                        disabled={workflow.pending}
                    >
                        Retry save
                    </Button>
                    <Button
                        disabled={workflow.pending}
                        onClick={() =>
                            formRef.current &&
                            workflow.recoverAt(
                                props.recoveryHref,
                                formRef.current,
                            )
                        }
                    >
                        Reload
                    </Button>
                    <Button
                        disabled={workflow.pending}
                        onClick={() =>
                            formRef.current &&
                            workflow.recoverAt(
                                props.signInHref,
                                formRef.current,
                            )
                        }
                    >
                        Sign in again
                    </Button>
                </>
            ) : (
                <>
                    {f.back_href &&
                        !(
                            props.dialog && f.back_href === props.postCycleHref
                        ) &&
                        link(f.back_href, f.back_label || "← Back to model")}
                    {f.cancel_href &&
                        !["done", "cancel", "by-hand"].includes(f.stage) &&
                        !f.correction &&
                        (props.postCycleHref &&
                        values.target_kind === "flow" ? (
                            <Button
                                type="button"
                                variant="text-danger"
                                disabled={frozen}
                                onClick={cancelDraft}
                            >
                                {props.dialog ? "Cancel action" : "Cancel"}
                            </Button>
                        ) : (
                            link(f.cancel_href, "Cancel")
                        ))}
                    {link(f.undo_href, f.undo_label || "Undo advancement")}
                    {link(
                        f.done_href,
                        props.dialog?.fromHistory ? "Back to history" : "Done",
                        f.weapon_bearer_href || f.visit_href || f.tactics_href
                            ? "default"
                            : "primary",
                    )}
                    {f.submit_label && !f.recovery_only && (
                        <Button
                            type="submit"
                            variant={f.submit_variant || "primary"}
                            disabled={
                                frozen ||
                                !!missingChoice ||
                                (f.stage === "choose" &&
                                    !!f.fittings &&
                                    !canReviewFittings(
                                        f.fittings,
                                        values.selection,
                                    )) ||
                                (f.stage === "choose" &&
                                    !!f.weaponProfiles &&
                                    !values.selection) ||
                                (f.stage === "choose" &&
                                    !!effects &&
                                    !selectedEffects.length)
                            }
                        >
                            {manual?.submit || f.submit_label}
                        </Button>
                    )}
                </>
            )}
        </FormActions>
    );
    const lead = [
        props.modelName,
        props.postCycleName,
        f.earned_threshold && `Earned at ${f.earned_threshold}`,
    ]
        .filter(Boolean)
        .join(" · ");
    const progress = !acknowledged &&
        !recovering &&
        (!props.dialog ||
            (f.steps.length > 3 && !["done", "undo"].includes(f.stage))) &&
        f.steps.some((step) => step.current) && (
            <FlowProgress
                steps={f.steps}
                layout={props.dialog ? "inline" : "sidebar"}
                onNavigate={leave}
                disabled={frozen}
            />
        );
    const form = {
        ref: formRef,
        action: props.action,
        "aria-busy": workflow.pending,
        onClickCapture(event) {
            if (
                frozen &&
                event.target instanceof Element &&
                event.target.closest("a[href]")
            )
                event.preventDefault();
        },
    } satisfies ComponentProps<"form">;
    function renderFields() {
        return (
            <>
                {metadata.map((name) => (
                    <input
                        type="hidden"
                        key={name}
                        name={name}
                        value={values[name] || ""}
                    />
                ))}
                {props.hiddenFields
                    .filter((name) => !metadata.includes(name))
                    .map((name) => (
                        <input
                            type="hidden"
                            key={name}
                            name={name}
                            value={
                                name === "selection" &&
                                f.effectSelection &&
                                !workflow.uncertain &&
                                !workflow.conflicted
                                    ? selectedEffects.join(",")
                                    : values[name] || ""
                            }
                        />
                    ))}
                {f.decline_promotion && (
                    <>
                        <input
                            type="hidden"
                            name="request_key"
                            value={values.request_key || ""}
                        />
                        {values.decline_promotion && (
                            <input
                                type="hidden"
                                name="decline_promotion"
                                value={values.decline_promotion}
                            />
                        )}
                    </>
                )}
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={props.csrfToken}
                />
                {recovery}
                {!acknowledged && !recovering && (
                    <>
                        {f.stage === "visit-blocked" && (
                            <FormSection
                                title="Another Trading Post visit is open"
                                boxed
                            >
                                {f.blocked_visit_href ? (
                                    <>
                                        <p>
                                            Finish the open visit before adding
                                            points for this cycle. Finishing
                                            discards its unspent Trade Points.
                                        </p>
                                        {link(
                                            f.blocked_visit_href,
                                            "Manage existing visit",
                                            "primary",
                                        )}
                                    </>
                                ) : (
                                    <p>
                                        Ask the gang owner to finish the open
                                        visit from Actions on the gang page.
                                        Then resume this fighter’s action.
                                    </p>
                                )}
                            </FormSection>
                        )}
                        {f.prices.length > 0 && (
                            <FormSection title="Price" boxed>
                                {f.prices.map((price, index) => (
                                    <PaymentFigures
                                        key={index}
                                        figures={price}
                                    />
                                ))}
                            </FormSection>
                        )}
                        {!f.tracking_unavailable && !f.recovery_only && (
                            <>
                                {f.stage === "start" && (
                                    <FormSection boxed>
                                        <RadioCards
                                            legend="Choose a result"
                                            min="min(100%, 18rem)"
                                            errors={errors.outcome || []}
                                        >
                                            {f.outcomes.map((outcome) => (
                                                <RadioCard
                                                    key={outcome.key}
                                                    name="outcome"
                                                    value={outcome.key}
                                                    label={outcome.name}
                                                    description={
                                                        outcome.description
                                                    }
                                                    wrap
                                                    checked={
                                                        values.outcome ===
                                                        outcome.key
                                                    }
                                                    disabled={frozen}
                                                    onChange={() =>
                                                        change(
                                                            "outcome",
                                                            outcome.key,
                                                        )
                                                    }
                                                />
                                            ))}
                                        </RadioCards>
                                    </FormSection>
                                )}
                                {f.stage === "choose" && f.effectSelection && (
                                    <FormSection
                                        title={f.effectSelection.type}
                                        boxed
                                    >
                                        <Stack>
                                            {f.effectSelection.guidance && (
                                                <p>
                                                    {f.effectSelection.guidance}
                                                </p>
                                            )}
                                            {f.effectSelection.anotherModel &&
                                                patients.length > 0 && (
                                                    <FighterChoices
                                                        choices={patients}
                                                        name="effect-patient"
                                                        legend="Fighter to treat"
                                                        frozen={frozen}
                                                        value={patient}
                                                        onChange={(next) => {
                                                            setChosenPatient(
                                                                next,
                                                            );
                                                            const eligible = (
                                                                effects?.choices ||
                                                                []
                                                            ).filter(
                                                                (row) =>
                                                                    row.patient ===
                                                                        next &&
                                                                    !row.disabled,
                                                            );
                                                            change(
                                                                "selection",
                                                                eligible.length ===
                                                                    1
                                                                    ? eligible[0]
                                                                          .key
                                                                    : "",
                                                            );
                                                        }}
                                                    />
                                                )}
                                            {availableEffects.length ? (
                                                <>
                                                    <p>
                                                        Select the effects to
                                                        remove for{" "}
                                                        {
                                                            f.effectSelection
                                                                .unitPrice
                                                        }
                                                        ¢ each.
                                                    </p>
                                                    <TickList>
                                                        {availableEffects.map(
                                                            (row) => (
                                                                <TickListOption
                                                                    key={
                                                                        row.key
                                                                    }
                                                                    name=""
                                                                    value={
                                                                        row.key
                                                                    }
                                                                    label={
                                                                        row.disabled
                                                                            ? row.label +
                                                                              " (cannot be removed)"
                                                                            : row.label
                                                                    }
                                                                    checked={selectedEffects.includes(
                                                                        row.key,
                                                                    )}
                                                                    disabled={
                                                                        frozen ||
                                                                        (row.disabled &&
                                                                            !checkedKeys.has(
                                                                                row.key,
                                                                            ))
                                                                    }
                                                                    onChange={(
                                                                        checked,
                                                                    ) =>
                                                                        change(
                                                                            "selection",
                                                                            (checked
                                                                                ? [
                                                                                      ...selectedEffects,
                                                                                      row.key,
                                                                                  ]
                                                                                : selectedEffects.filter(
                                                                                      (
                                                                                          key,
                                                                                      ) =>
                                                                                          key !==
                                                                                          row.key,
                                                                                  )
                                                                            ).join(
                                                                                ",",
                                                                            ),
                                                                        )
                                                                    }
                                                                />
                                                            ),
                                                        )}
                                                    </TickList>
                                                    <LiveRegion>
                                                        <Tally
                                                            facts={[
                                                                {
                                                                    label: "Selection price",
                                                                    value: `${Math.max(0, selectedEffects.length * f.effectSelection.unitPrice - (f.effectSelection.discount || 0))}¢`,
                                                                    sub:
                                                                        f
                                                                            .effectSelection
                                                                            .discount &&
                                                                        selectedEffects.length
                                                                            ? `${selectedEffects.length} × ${f.effectSelection.unitPrice}¢ − ${Math.min(f.effectSelection.discount, selectedEffects.length * f.effectSelection.unitPrice)}¢ (${f.effectSelection.discountSource})`
                                                                            : "",
                                                                    ruled: true,
                                                                    strong: true,
                                                                },
                                                            ]}
                                                        />
                                                    </LiveRegion>
                                                </>
                                            ) : patients.length ? null : (
                                                <p>
                                                    {f.effectSelection
                                                        .anotherModel
                                                        ? "No other fighter has an injury this action can remove."
                                                        : "This model has no matching effects to remove."}
                                                </p>
                                            )}
                                            {!!errors.selection?.length && (
                                                <FieldErrors
                                                    errors={errors.selection}
                                                />
                                            )}
                                        </Stack>
                                    </FormSection>
                                )}
                                {f.stage === "choose" &&
                                    f.modelChoices &&
                                    (!f.medicalOptions ||
                                        !f.modelChoices.length) && (
                                        <FormSection
                                            title={
                                                f.modelChoices.length
                                                    ? undefined
                                                    : "Choose fighter"
                                            }
                                            boxed
                                        >
                                            {f.modelChoices.length ? (
                                                <FighterChoices
                                                    choices={f.modelChoices}
                                                    deliberate={
                                                        f.requireTargetSelection
                                                    }
                                                    value={
                                                        values.selection || ""
                                                    }
                                                    legend="Choose fighter"
                                                    name="selection"
                                                    frozen={frozen}
                                                    errors={errors.selection}
                                                    onChange={(next) =>
                                                        change(
                                                            "selection",
                                                            next,
                                                        )
                                                    }
                                                />
                                            ) : (
                                                <p>
                                                    No other fighter in this
                                                    gang meets the requirements
                                                    for this action.
                                                </p>
                                            )}
                                        </FormSection>
                                    )}
                                {f.stage === "choose" &&
                                    f.medicalOptions &&
                                    f.modelChoices &&
                                    f.modelChoices.length > 0 && (
                                        <MedicalOptions
                                            frozen={frozen}
                                            settings={f.medicalOptions}
                                            choices={f.modelChoices}
                                            values={values}
                                            change={change}
                                            errors={errors}
                                        />
                                    )}
                                {f.stage === "choose" && f.tacticTables && (
                                    <FormSection
                                        title={
                                            f.tacticTables.length
                                                ? undefined
                                                : "Gang Tactics table"
                                        }
                                        boxed
                                    >
                                        <Stack spacing="compact">
                                            {f.tacticTables.length ? (
                                                <RadioCards
                                                    legend="Choose a Gang Tactics table"
                                                    errors={errors.selection}
                                                >
                                                    {f.tacticTables.map(
                                                        (table) => (
                                                            <RadioCard
                                                                key={
                                                                    table.value
                                                                }
                                                                name="selection"
                                                                value={
                                                                    table.value
                                                                }
                                                                label={
                                                                    table.label
                                                                }
                                                                description={
                                                                    table.description
                                                                }
                                                                checked={
                                                                    values.selection ===
                                                                    table.value
                                                                }
                                                                disabled={
                                                                    frozen ||
                                                                    table.full
                                                                }
                                                                onChange={() =>
                                                                    change(
                                                                        "selection",
                                                                        table.value,
                                                                    )
                                                                }
                                                            />
                                                        ),
                                                    )}
                                                </RadioCards>
                                            ) : (
                                                <p>
                                                    This gang has no Gang
                                                    Tactics tables.
                                                </p>
                                            )}
                                        </Stack>
                                    </FormSection>
                                )}
                                {f.stage === "choose" && f.weaponProfiles && (
                                    <WeaponChoices
                                        rows={f.weaponProfiles}
                                        value={values.selection || ""}
                                        frozen={frozen}
                                        errors={errors.selection}
                                        onChange={(value) =>
                                            change("selection", value)
                                        }
                                    />
                                )}
                                {f.stage === "choose" && f.fittings && (
                                    <FittingChoices
                                        options={f.fittings}
                                        value={values.selection}
                                        disabled={frozen}
                                        errors={errors.selection}
                                        onChange={(value) =>
                                            change("selection", value)
                                        }
                                    />
                                )}
                                {!f.fittings &&
                                    !f.weaponProfiles &&
                                    !f.effectSelection &&
                                    !f.tacticTables &&
                                    !f.modelChoices &&
                                    ["choose", "correct"].includes(f.stage) && (
                                        <FormSection title="Choose tier" boxed>
                                            {!!errors.selection?.length && (
                                                <FieldErrors
                                                    errors={errors.selection}
                                                />
                                            )}
                                            {f.items.length ? (
                                                f.items.map((item) => (
                                                    <RadioCards
                                                        key={item.key}
                                                        legend={item.name}
                                                        description={`Current: ${item.current}`}
                                                        min="min(100%, 18rem)"
                                                    >
                                                        <RadioCard
                                                            name="selection"
                                                            value={item.key}
                                                            label={item.tier}
                                                            details={
                                                                <ActionDetail>
                                                                    Model rating{" "}
                                                                    {
                                                                        item.before
                                                                    }
                                                                    ¢ →{" "}
                                                                    {item.after}
                                                                    ¢
                                                                </ActionDetail>
                                                            }
                                                            description={
                                                                item.effect
                                                            }
                                                            wrap
                                                            checked={
                                                                values.selection ===
                                                                item.key
                                                            }
                                                            disabled={frozen}
                                                            onChange={() =>
                                                                change(
                                                                    "selection",
                                                                    item.key,
                                                                )
                                                            }
                                                        ></RadioCard>
                                                    </RadioCards>
                                                ))
                                            ) : (
                                                <ActionText>
                                                    No carried item has an
                                                    available tier.
                                                </ActionText>
                                            )}
                                        </FormSection>
                                    )}
                                {f.stage === "roll" && f.roll && (
                                    <FormSection boxed>
                                        <RollControls
                                            props={f.roll}
                                            values={values}
                                            errors={errors}
                                            frozen={frozen}
                                            change={change}
                                        />
                                    </FormSection>
                                )}
                                {f.stage === "advancement" && (
                                    <FormSection
                                        boxed
                                        title={f.advancement_title}
                                        description={f.promotion_description}
                                    >
                                        {f.roll_value != null && (
                                            <RollResult
                                                total={f.roll_value}
                                                dice="2D6"
                                                description={f.roll_explanation}
                                            />
                                        )}
                                        <RadioCards
                                            legend=""
                                            min="min(100%, 18rem)"
                                            errors={errors.pickable_id || []}
                                        >
                                            {f.advancements.length ? (
                                                f.advancements.map((option) => (
                                                    <RadioCard
                                                        key={option.key}
                                                        name="pickable_id"
                                                        value={option.key}
                                                        label={option.name}
                                                        details={
                                                            <>
                                                                {f.threshold_roll && (
                                                                    <ActionDetail>
                                                                        Roll{" "}
                                                                        {
                                                                            option.minimum
                                                                        }
                                                                        +
                                                                    </ActionDetail>
                                                                )}
                                                                <ActionDetail>
                                                                    Rating +
                                                                    {
                                                                        option.rating
                                                                    }
                                                                    ¢
                                                                </ActionDetail>
                                                                {option.forcedRandom && (
                                                                    <ActionDetail>
                                                                        Roll for
                                                                        this
                                                                        skill.
                                                                    </ActionDetail>
                                                                )}
                                                            </>
                                                        }
                                                        wrap
                                                        checked={
                                                            values.pickable_id ===
                                                            option.key
                                                        }
                                                        disabled={frozen}
                                                        onChange={() =>
                                                            change(
                                                                "pickable_id",
                                                                option.key,
                                                            )
                                                        }
                                                    ></RadioCard>
                                                ))
                                            ) : (
                                                <ActionText>
                                                    No advancement can change
                                                    this model.
                                                </ActionText>
                                            )}
                                        </RadioCards>
                                        {f.decline_promotion && (
                                            <Button
                                                type="submit"
                                                data-intent="decline"
                                                formNoValidate
                                                disabled={frozen}
                                            >
                                                Keep current rank and roll 2D6
                                            </Button>
                                        )}
                                    </FormSection>
                                )}
                                {f.stage === "skill" && (
                                    <FormSection
                                        boxed
                                        title={f.skill_title}
                                        description={
                                            f.skill_random && f.skill_resolved
                                                ? undefined
                                                : f.skill_description
                                        }
                                    >
                                        {f.skillResultRoll && (
                                            <RollResult
                                                total={f.skillResultRoll.total}
                                                dice="D6"
                                                faces={[
                                                    f.skillResultRoll.total,
                                                ]}
                                                description={
                                                    <>
                                                        <strong
                                                            className={
                                                                choiceRecipes
                                                                    .rollResult
                                                                    .landing
                                                            }
                                                        >
                                                            {f.skill_selected ||
                                                                f
                                                                    .skillResultRoll
                                                                    .resultName}
                                                        </strong>
                                                        {f.skill_selected_group &&
                                                            ` · ${f.skill_selected_group}`}
                                                        {f.skillResultRoll
                                                            .unavailableReason && (
                                                            <span className="block">
                                                                {
                                                                    f
                                                                        .skillResultRoll
                                                                        .unavailableReason
                                                                }
                                                            </span>
                                                        )}
                                                    </>
                                                }
                                            />
                                        )}
                                        {f.skill_random ? (
                                            f.skill_resolved ? (
                                                <ActionText>
                                                    {f.skill_confirmation}
                                                </ActionText>
                                            ) : f.correction ? (
                                                <ActionText>
                                                    This result needs a recorded
                                                    D6 roll. Choose a result
                                                    supported by the existing
                                                    rolls.
                                                </ActionText>
                                            ) : f.skillRoll?.choices?.options
                                                  .length ? (
                                                <RollControls
                                                    props={f.skillRoll}
                                                    values={values}
                                                    errors={errors}
                                                    frozen={frozen}
                                                    change={change}
                                                />
                                            ) : (
                                                <ActionText>
                                                    {f.skill_empty}
                                                </ActionText>
                                            )
                                        ) : (
                                            <>
                                                {!!errors.skill_id?.length && (
                                                    <FieldErrors
                                                        errors={errors.skill_id}
                                                    />
                                                )}
                                                {f.skillGroups.length ? (
                                                    f.skillGroups.map(
                                                        (group) => (
                                                            <RadioCards
                                                                key={group.key}
                                                                legend={
                                                                    group.name
                                                                }
                                                                min="min(100%, 18rem)"
                                                            >
                                                                {group.skills.map(
                                                                    (skill) => (
                                                                        <RadioCard
                                                                            key={
                                                                                skill.key
                                                                            }
                                                                            name="skill_id"
                                                                            value={
                                                                                skill.key
                                                                            }
                                                                            label={
                                                                                skill.name
                                                                            }
                                                                            checked={
                                                                                values.skill_id ===
                                                                                skill.key
                                                                            }
                                                                            disabled={
                                                                                frozen
                                                                            }
                                                                            onChange={() =>
                                                                                change(
                                                                                    "skill_id",
                                                                                    skill.key,
                                                                                )
                                                                            }
                                                                        />
                                                                    ),
                                                                )}
                                                            </RadioCards>
                                                        ),
                                                    )
                                                ) : (
                                                    <ActionText>
                                                        {f.skill_empty}
                                                    </ActionText>
                                                )}
                                                {f.skillGroups.length > 0 && (
                                                    <ActionText>
                                                        {f.skill_confirmation}
                                                    </ActionText>
                                                )}
                                            </>
                                        )}
                                        {f.attempts.length > 0 && (
                                            <details
                                                open={
                                                    f.skill_random &&
                                                    !f.skill_resolved &&
                                                    !f.skillResultRoll
                                                }
                                            >
                                                <summary className="cursor-pointer">
                                                    <Text
                                                        as="span"
                                                        variant="summary"
                                                    >
                                                        Roll history
                                                    </Text>
                                                </summary>
                                                <div className="mt-3">
                                                    <ActionAttempts
                                                        attempts={f.attempts}
                                                    />
                                                </div>
                                            </details>
                                        )}
                                    </FormSection>
                                )}
                                {[
                                    "review",
                                    "done",
                                    "on-hold",
                                    "undo",
                                    "by-hand",
                                    "cancel",
                                ].includes(f.stage) && (
                                    <>
                                        {f.stage === "review" &&
                                        f.reviewChoice &&
                                        (f.reviewChoice.modifiers?.length ||
                                            f.reviewChoice.boon ||
                                            f.reviewChoice.choice ||
                                            f.reviewChoice.previous) ? (
                                            <RollChoices
                                                review={f.reviewChoice}
                                                values={values}
                                                frozen={frozen}
                                                change={change}
                                            />
                                        ) : null}
                                        {f.diceEntry && plan && (
                                            <DiceEntry
                                                plan={plan}
                                                spec={f.diceEntry}
                                                raw={values.table_dice || ""}
                                                change={(raw) =>
                                                    change("table_dice", raw)
                                                }
                                                frozen={frozen}
                                            />
                                        )}
                                        <ActionFacts
                                            facts={rollFacts(f, values)}
                                            backHref={
                                                props.dialog
                                                    ? f.back_href
                                                    : undefined
                                            }
                                            completedAction={link(
                                                f.weapon_bearer_href ||
                                                    f.tactics_href ||
                                                    f.visit_href,
                                                f.weapon_bearer_href
                                                    ? f.weapon_bearer_label ||
                                                          "View fighter card"
                                                    : f.tactics_href
                                                      ? "View gang tactics"
                                                      : "View gang visit",
                                                "primary",
                                            )}
                                            modelName={props.modelName}
                                            frozen={frozen}
                                            onNavigate={leave}
                                        />
                                    </>
                                )}
                                {f.stage === "reopen" && (
                                    <FormSection
                                        title="Undo marking as applied"
                                        boxed
                                    >
                                        <p>
                                            Make this earned use available again
                                            for {props.modelName}?
                                        </p>
                                        <p>
                                            Its recorded rolls and choices are
                                            kept.
                                        </p>
                                    </FormSection>
                                )}
                            </>
                        )}
                    </>
                )}
            </>
        );
    }
    return (
        <BusyControlScope value={workflow.pending ? busyControl : null}>
            {props.dialog ? (
                <Dialog
                    title={props.title}
                    lead={lead}
                    closeLabel="Close"
                    onDismiss={() =>
                        props.dialog?.dismiss(recovering, acknowledged?.nextUrl)
                    }
                    onSubmit={save}
                    pending={workflow.pending}
                    formProps={{ ...form, method: "post" }}
                    footer={footer}
                >
                    {progress}
                    {renderFields()}
                </Dialog>
            ) : (
                <WorkflowPage
                    {...form}
                    method="post"
                    title={props.title}
                    lead={lead}
                    onSubmit={save}
                    breadcrumb={
                        <Breadcrumbs
                            items={[
                                { label: props.gangName, href: props.gangHref },
                                props.postCycleHref
                                    ? {
                                          label: "Post-cycle sequence",
                                          href: props.postCycleHref,
                                      }
                                    : {
                                          label: props.modelName,
                                          href: props.modelHref,
                                      },
                                { label: props.title },
                            ]}
                        />
                    }
                    progress={progress}
                    footer={footer}
                >
                    {renderFields()}
                </WorkflowPage>
            )}
        </BusyControlScope>
    );
}
