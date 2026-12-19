import { type ReactNode, useEffect, useRef, useState } from "react";
import { Die } from "../ui/RollResult";
import { createPortal } from "react-dom";
import { SideJobFields } from "./SideJobFields";
import { useScenarioPicks } from "./useScenarioPicks";
import {
    Alert,
    Button,
    ButtonLink,
    Dialog,
    Field,
    FormActions,
    Icon,
    NativeSelect,
    SectionHeading,
    Text,
    InlineGroup,
} from "../ui";

type Entry = {
    roll: number;
    name: string;
    text: string;
    parts?: [string, boolean][];
    image: string;
    imageAlt?: string;
};

type SideJobSet = {
    key: string;
    name: string;
    label: string;
    entries: Entry[];
};

// Retain the originating set so side-job results can be rerolled.
export type Result = {
    key: string;
    heading: string;
    entry: Entry;
    set?: string;
};

// Picks can be empty, leave, a set key for a random result, or a set and
// roll such as escher-3.
function setOf(pick: string, sets: SideJobSet[]) {
    return sets.find(
        (found) => pick === found.key || pick.startsWith(`${found.key}-`),
    );
}

export function EntryText({ entry }: { entry: Entry }) {
    return (
        <>
            {(entry.parts ?? [[entry.text, false]]).map(
                ([words, bold], index) =>
                    bold ? <strong key={index}>{words}</strong> : words,
            )}
        </>
    );
}

export function ScenarioResults({
    results,
    onReroll,
    disabled,
}: {
    results: Result[];
    onReroll?: (key: string, heading: string, set: string) => void;
    disabled?: boolean;
}) {
    return (
        <div
            className="divide-y divide-box-border rounded-control border border-box-border"
            aria-label="Selected scenario components"
        >
            {results.map(({ key, heading, entry, set }) => (
                <details key={key} className="group">
                    <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 px-3 py-2 focus-ring [&::-webkit-details-marker]:hidden">
                        <div className="min-w-0 flex-1">
                            <Text as="span" variant="caption" className="block">
                                {heading}
                            </Text>
                            <Text
                                as="span"
                                variant="small-label"
                                className="block"
                            >
                                {entry.name}
                            </Text>
                        </div>
                        <Die value={entry.roll} compact />
                        <Icon
                            name="chevron-down"
                            className="size-4 shrink-0 text-muted group-open:rotate-180"
                        />
                    </summary>
                    <div className="space-y-2 px-3 pb-3">
                        <Text variant="small">
                            <EntryText entry={entry} />
                        </Text>
                        {entry.image && (
                            <img
                                className="w-full max-w-sm"
                                src={entry.image}
                                alt={
                                    entry.imageAlt ||
                                    `${heading}: ${entry.name}`
                                }
                            />
                        )}
                        {set && onReroll && (
                            <Button
                                size="sm"
                                variant="default"
                                disabled={disabled}
                                aria-label={`Reroll ${heading}`}
                                onClick={() => onReroll(key, heading, set)}
                            >
                                Reroll
                            </Button>
                        )}
                    </div>
                </details>
            ))}
        </div>
    );
}

export type BattleScenarioProps = {
    rollUrl: string;
    valueRolls?: Record<string, string>;
    onRollsChange?: (rolls: Record<string, string>) => void;
    onBusyChange?: (pending: boolean) => void;
    disabled?: boolean;
    save?: {
        printUrl: string;
        submit: (choices: URLSearchParams, done: () => void) => void;
        pending: boolean;
        feedback?: ReactNode;
        errors?: Record<string, string[]>;
        clearFeedback?: () => void;
    };
    rolls: Record<string, string>;
    tables: {
        key: string;
        name: string;
        entries: Entry[];
    }[];
    sideJobKeys?: string[];
    sideJobLimit?: number;
    sideJobSets?: SideJobSet[];
    referencedSideJobSets?: SideJobSet[];
};

export function BattleScenario(props: BattleScenarioProps) {
    const [localRolls, setLocalRolls] = useState(props.rolls);
    const rolls = props.valueRolls ?? localRolls;
    function setRolls(next: Record<string, string>) {
        setLocalRolls(next);
        props.onRollsChange?.(next);
    }
    const sideJobKeys = props.sideJobKeys ?? [];
    const sideJobSets = props.sideJobSets ?? [];
    const resultSets = [...sideJobSets, ...(props.referencedSideJobSets ?? [])];
    const initialSidePicks = sideJobKeys.flatMap((key) => {
        const value = props.rolls[key];
        if (!value) return [];
        const set = setOf(value.includes("-") ? value : "general", resultSets);
        return set ? [set.key] : [];
    });
    const { picks, sidePicks, setPicks, setSidePicks } = useScenarioPicks({
        tableKeys: props.tables.map((table) => table.key),
        sideJobKeys,
        limit: props.sideJobLimit ?? 6,
        initialSidePicks: initialSidePicks.length ? initialSidePicks : [""],
    });
    const [generating, setPending] = useState(false);
    const pending = props.save?.pending ?? generating;
    const [error, setError] = useState("");
    const [optionsOpen, setOptionsOpen] = useState(false);

    const [reroll, setReroll] = useState<{
        key: string;
        heading: string;
        set: string;
    } | null>(null);
    const root = useRef<HTMLElement>(null);
    const request = useRef<AbortController | null>(null);
    const attached = !!props.save;
    useEffect(() => {
        const form = attached ? null : root.current?.closest("form");
        const guard = (event: Event) => {
            if (request.current) {
                event.preventDefault();
                setError("Wait for the scenario to finish generating.");
            }
        };
        form?.addEventListener("submit", guard);
        return () => {
            form?.removeEventListener("submit", guard);
            request.current?.abort();
        };
    }, [attached]);
    let invalid = props.tables.some(
        (table) =>
            rolls[table.key] &&
            !table.entries.some(
                (entry) => String(entry.roll) === rolls[table.key],
            ),
    );
    const found: Result[] = props.tables.flatMap((table) => {
        const entry = table.entries.find(
            (entry) => String(entry.roll) === rolls[table.key],
        );
        return entry ? [{ key: table.key, heading: table.name, entry }] : [];
    });
    // Side-job values combine set and roll, such as escher-3. Bare rolls
    // use the General set.
    let place = 0;
    for (const key of sideJobKeys) {
        const value = rolls[key];
        if (!value) continue;
        place += 1;
        const dash = value.lastIndexOf("-");
        const [setKey, roll] =
            dash >= 0
                ? [value.slice(0, dash), value.slice(dash + 1)]
                : ["general", value];
        const set = resultSets.find((found) => found.key === setKey);
        const entry = set?.entries.find((entry) => String(entry.roll) === roll);
        if (!set || !entry) invalid = true;
        else
            found.push({
                key,
                heading: `Side job ${place} (${set.name})`,
                entry,
                set: set.key,
            });
    }
    const results = invalid ? [] : found;
    const query = new URLSearchParams(
        Object.entries(rolls).filter(([, value]) => value),
    );

    function menuChoices() {
        const choices = new URLSearchParams({ generate: "1", format: "json" });
        for (const [key, value] of Object.entries(picks))
            choices.set(key + "_pick", value);
        if (sideJobKeys.length) {
            sidePicks.forEach((pick, index) => {
                if (pick) choices.set(sideJobKeys[index] + "_pick", pick);
            });
            choices.set("side_jobs", String(sidePicks.length));
        }
        return choices;
    }
    // Send the current scenario so the server can replace one side job and
    // exclude its existing result.
    function rerollChoices(target: string, set: string) {
        const choices = new URLSearchParams({
            format: "json",
            reroll: target,
            reroll_set: set,
        });
        for (const [key, value] of Object.entries(rolls))
            if (value) choices.set(key, value);
        return choices;
    }
    // Update the corresponding generation menu only when populated menus
    // and results still map one to one.
    function pickRerolledSet(target: string, set: string) {
        const sideJobs = results.filter((result) => result.set);
        const giving = sidePicks.flatMap((pick, index) =>
            pick && pick !== "leave" ? [index] : [],
        );
        if (giving.length !== sideJobs.length) return;
        const at = giving[sideJobs.findIndex((r) => r.key === target)];
        setSidePicks(
            sidePicks.map((pick, index) => (index === at ? set : pick)),
        );
    }
    async function generate(
        choices = menuChoices(),
        done: () => void = () => {},
    ) {
        if (request.current || props.disabled) return;
        if (props.save) {
            props.save.submit(choices, done);
            return;
        }
        const controller = new AbortController();
        request.current = controller;
        setPending(true);
        props.onBusyChange?.(true);
        setError("");
        const failure = "The scenario could not be generated. Try again.";
        try {
            const url = new URL(props.rollUrl, window.location.href);
            url.search = choices.toString();
            const response = await fetch(url.href, {
                signal: controller.signal,
                headers: { Accept: "application/json" },
            });
            if (
                !response.headers
                    .get("content-type")
                    ?.includes("application/json")
            )
                throw new Error();
            const data = await response.json();
            if (!response.ok) {
                setError(data.errors?.join(" ") || failure);
                return;
            }
            setError("");
            setRolls(
                Object.fromEntries(
                    Object.entries(data.rolls).map(([key, value]) => [
                        key,
                        String(value),
                    ]),
                ),
            );
            done();
        } catch {
            if (!controller.signal.aborted) setError(failure);
        } finally {
            request.current = null;
            if (!controller.signal.aborted) {
                setPending(false);
                props.onBusyChange?.(false);
            }
        }
    }
    return (
        <section
            ref={root}
            className="space-y-3"
            aria-label="Generated scenario"
            aria-busy={pending}
        >
            {invalid && (
                <Alert tone="error" dismissible={false}>
                    This link names a scenario component that is not on its
                    table. Generate the scenario again.
                </Alert>
            )}
            {[...props.tables.map((table) => table.key), ...sideJobKeys].map(
                (key) => (
                    <input
                        key={key}
                        type="hidden"
                        name={key}
                        value={rolls[key] ?? ""}
                    />
                ),
            )}
            {results.length > 0 && (
                <ScenarioResults
                    results={results}
                    disabled={pending || !sideJobSets.length || props.disabled}
                    onReroll={(key, heading, set) =>
                        setReroll({
                            key,
                            heading,
                            set: sideJobSets.some((each) => each.key === set)
                                ? set
                                : (sideJobSets[0]?.key ?? ""),
                        })
                    }
                />
            )}
            {(results.length === 0 || optionsOpen) && (
                <section
                    className="space-y-3 rounded-control border border-box-border p-3"
                    aria-label="Scenario generation choices"
                >
                    <div>
                        <SectionHeading level={3} variant="compact">
                            {results.length
                                ? "Change scenario components"
                                : "Choose scenario components"}
                        </SectionHeading>
                        <Text variant="supporting" className="mt-1">
                            Choose results or leave components out, then
                            generate the scenario.
                        </Text>
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {props.tables.map((table) => (
                            <Field
                                key={table.key}
                                label={table.name}
                                htmlFor={`preview-${table.key}`}
                                errors={
                                    props.save?.errors?.[`${table.key}_pick`]
                                }
                            >
                                <NativeSelect
                                    id={`preview-${table.key}`}
                                    disabled={pending || props.disabled}
                                    value={picks[table.key] ?? "roll"}
                                    onChange={(event) => {
                                        props.save?.clearFeedback?.();
                                        setPicks({
                                            ...picks,
                                            [table.key]: event.target.value,
                                        });
                                    }}
                                >
                                    <option value="roll">Roll a D6</option>
                                    <option value="leave">Leave out</option>
                                    {table.entries.map((entry) => (
                                        <option
                                            key={entry.roll}
                                            value={entry.roll}
                                        >
                                            {entry.name}
                                        </option>
                                    ))}
                                </NativeSelect>
                            </Field>
                        ))}
                    </div>
                    {sideJobKeys.length > 0 && (
                        <div className="border-t border-box-border pt-3">
                            <SectionHeading
                                level={4}
                                variant="compact"
                                className="mb-2"
                            >
                                Side jobs
                            </SectionHeading>
                            <SideJobFields
                                prefix="preview"
                                picks={sidePicks}
                                sets={sideJobSets}
                                referencedSets={props.referencedSideJobSets}
                                keys={sideJobKeys}
                                limit={props.sideJobLimit ?? 6}
                                disabled={pending || props.disabled}
                                errors={props.save?.errors}
                                onChange={(values) => {
                                    props.save?.clearFeedback?.();
                                    setSidePicks(values);
                                }}
                            />
                        </div>
                    )}
                </section>
            )}
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
            {props.save?.feedback}
            <InlineGroup>
                <Button
                    onClick={() =>
                        generate(menuChoices(), () => setOptionsOpen(false))
                    }
                    disabled={pending || props.disabled}
                    size="sm"
                    busy={pending}
                >
                    {results.length ? "Generate again" : "Generate scenario"}
                </Button>
                {results.length > 0 && (
                    <>
                        <Button
                            size="sm"
                            variant="ghost"
                            disabled={pending || props.disabled}
                            onClick={() => setOptionsOpen(!optionsOpen)}
                        >
                            {optionsOpen
                                ? "Hide generation choices"
                                : "Change components"}
                        </Button>
                        {!props.save && (
                            <Button
                                onClick={() => {
                                    setRolls({});
                                    setOptionsOpen(false);
                                }}
                                variant="ghost"
                                disabled={pending || props.disabled}
                                size="sm"
                            >
                                Remove scenario
                            </Button>
                        )}
                        {props.save && (
                            <ButtonLink
                                href={props.save.printUrl}
                                size="sm"
                                target="_blank"
                                rel="noopener"
                            >
                                Print
                            </ButtonLink>
                        )}
                        <ButtonLink
                            href={`${props.rollUrl}?${query}`}
                            size="sm"
                            target="_blank"
                            rel="noopener"
                        >
                            View scenario
                        </ButtonLink>
                    </>
                )}
            </InlineGroup>
            {/* On the battle form this panel sits inside the page's form,
                and a dialog's form may not nest in it. */}
            {reroll &&
                createPortal(
                    <Dialog
                        title={`Reroll ${reroll.heading.split(" (")[0].toLowerCase()}`}
                        lead="Choose the set to roll on. The rest of the scenario stays the same."
                        onDismiss={() => setReroll(null)}
                        onSubmit={(event) => {
                            event.preventDefault();
                            const { key, set } = reroll;
                            setReroll(null);
                            generate(rerollChoices(key, set), () =>
                                pickRerolledSet(key, set),
                            );
                        }}
                    >
                        <Field label="Side job set" htmlFor="reroll-set">
                            <NativeSelect
                                id="reroll-set"
                                value={reroll.set}
                                onChange={(event) =>
                                    setReroll({
                                        ...reroll,
                                        set: event.target.value,
                                    })
                                }
                            >
                                {sideJobSets.map((each) => (
                                    <option key={each.key} value={each.key}>
                                        {each.label}
                                    </option>
                                ))}
                            </NativeSelect>
                        </Field>
                        <FormActions>
                            <Button
                                variant="ghost"
                                onClick={() => setReroll(null)}
                            >
                                Cancel
                            </Button>
                            <Button type="submit" variant="success">
                                Reroll
                            </Button>
                        </FormActions>
                    </Dialog>,
                    document.body,
                )}
        </section>
    );
}
