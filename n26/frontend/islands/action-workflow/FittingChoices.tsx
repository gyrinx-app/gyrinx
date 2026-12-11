import { choiceTable, choiceRadioCell, choiceRadioRow } from "./choiceTable";
import {
    CheckboxCard,
    FieldErrors,
    FormSection,
    RadioOption,
    Stack,
    Table,
    Text,
} from "../../ui";

type Part = {
    key: string;
    name: string;
    value: number;
    source: string;
    notes: string[];
};
type Host = { key: string; name: string; parts: Part[]; options: Part[] };
export type FittingOptions = {
    hosts: Host[];
    maximum: number | null;
    credits: number | null;
};
type Selection = {
    host: string;
    remove: string;
    fit: string;
    override: boolean;
};

function selection(options: FittingOptions, value: string): Selection {
    const initial = {
        host: options.hosts.length === 1 ? options.hosts[0].key : "",
        remove: "",
        fit: "",
        override: false,
    };
    try {
        const saved: Selection = JSON.parse(value || "{}");
        const host = options.hosts.find((row) => row.key === saved?.host);
        if (!host) return initial;
        if (
            (saved.remove &&
                !host.parts.some(
                    (p) => p.key === saved.remove && p.source === "Fitted",
                )) ||
            (saved.fit && !host.options.some((p) => p.key === saved.fit))
        )
            return { ...initial, host: host.key };
        return {
            host: host.key,
            remove: saved.remove || "",
            fit: saved.fit || "",
            override: saved.override === true,
        };
    } catch {
        return initial;
    }
}

function state(options: FittingOptions, value: string) {
    const picked = selection(options, value);
    const host = options.hosts.find((row) => row.key === picked.host);
    const count =
        (host?.parts.length ?? 0) -
        Number(!!picked.remove) +
        Number(!!picked.fit);
    const fit = host?.options.find((row) => row.key === picked.fit);
    const tooExpensive =
        fit?.source === "Purchase" &&
        options.credits !== null &&
        fit.value > options.credits;
    return {
        tooExpensive,
        picked,
        host,
        count,
        over:
            !!picked.fit && options.maximum !== null && count > options.maximum,
    };
}

export function fittingSummary(options: FittingOptions, value: string) {
    const { host, picked } = state(options, value);
    if (!host) return [];
    const removed = host.parts.find((p) => p.key === picked.remove);
    const added = host.options.find((p) => p.key === picked.fit);
    const lines = [host.name];
    if (removed) lines.push(`Return to stash: ${removed.name}`);
    if (added)
        lines.push(
            added.source === "Purchase"
                ? `Buy and fit: ${added.name} (${added.value}¢)`
                : `Fit from stash: ${added.name}`,
        );
    return lines;
}

export function canReviewFittings(options: FittingOptions, value: string) {
    const { picked, host, over, tooExpensive } = state(options, value);
    return Boolean(
        host &&
        !tooExpensive &&
        (picked.remove || picked.fit) &&
        (!over || picked.override),
    );
}

function Parts({
    rows,
    name,
    value,
    disabled,
    onChange,
}: {
    rows: Part[];
    name: string;
    value: string;
    disabled: boolean;
    onChange: (key: string) => void;
}) {
    return (
        <Table density="compact" className={choiceTable}>
            <thead>
                <tr>
                    <th>Fitting</th>
                    <th>Source</th>
                    <th>{name === "remove" ? "Value" : "Price"}</th>
                </tr>
            </thead>
            <tbody>
                {rows.map((row) => (
                    <tr key={row.key} className={choiceRadioRow}>
                        <td className={choiceRadioCell}>
                            <RadioOption
                                name={name}
                                label={row.name}
                                value={row.key}
                                checked={row.key === value}
                                disabled={
                                    disabled ||
                                    (name === "remove" &&
                                        !!row.key &&
                                        row.source !== "Fitted")
                                }
                                onChange={() => onChange(row.key)}
                            />
                            {row.notes.map((note) => (
                                <Text key={note} variant="caption">
                                    {note}
                                </Text>
                            ))}
                        </td>
                        <td>{row.source}</td>
                        <td>
                            {row.key
                                ? name === "remove" || row.source === "Purchase"
                                    ? row.value + "¢"
                                    : "Free"
                                : "—"}
                        </td>
                    </tr>
                ))}
            </tbody>
        </Table>
    );
}

export function FittingChoices({
    options,
    value,
    disabled,
    errors,
    onChange,
}: {
    options: FittingOptions;
    value: string;
    disabled: boolean;
    errors?: string[];
    onChange: (value: string) => void;
}) {
    const { picked, host, count, over, tooExpensive } = state(options, value);
    const change = (patch: Partial<Selection>) =>
        onChange(JSON.stringify({ ...picked, override: false, ...patch }));
    const skip = { key: "", name: "", value: 0, source: "—", notes: [] };
    return (
        <Stack>
            {!!errors?.length && <FieldErrors errors={errors} />}
            {options.hosts.length !== 1 && (
                <FormSection title="Choose equipment" boxed>
                    {options.hosts.length ? (
                        <Table density="compact" className={choiceTable}>
                            <thead>
                                <tr>
                                    <th>Equipment</th>
                                    <th>Current fittings</th>
                                </tr>
                            </thead>
                            <tbody>
                                {options.hosts.map((row) => (
                                    <tr
                                        key={row.key}
                                        className={choiceRadioRow}
                                    >
                                        <td className={choiceRadioCell}>
                                            <RadioOption
                                                name="equipment"
                                                value={row.key}
                                                label={row.name}
                                                checked={
                                                    row.key === picked.host
                                                }
                                                disabled={disabled}
                                                onChange={() =>
                                                    change({
                                                        host: row.key,
                                                        remove: "",
                                                        fit: "",
                                                    })
                                                }
                                            />
                                        </td>
                                        <td>
                                            {row.parts
                                                .map((p) => p.name)
                                                .join(", ") || "None"}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    ) : (
                        <Text variant="body">
                            This fighter has no eligible equipment.
                        </Text>
                    )}
                </FormSection>
            )}
            {host && (
                <>
                    <FormSection
                        title="Remove a fitting"
                        description={`Return one fitting from ${host.name} to the gang stash.`}
                        boxed
                    >
                        {host.parts.length ? (
                            <Parts
                                rows={[
                                    { ...skip, name: "Keep all fittings" },
                                    ...host.parts,
                                ]}
                                name="remove"
                                value={picked.remove}
                                disabled={disabled}
                                onChange={(key) => change({ remove: key })}
                            />
                        ) : (
                            <Text variant="body">
                                No fittings are attached.
                            </Text>
                        )}
                    </FormSection>
                    <FormSection
                        title="Add a fitting"
                        description={
                            options.credits === null
                                ? "Gang credits are unlimited."
                                : `Available for fittings: ${options.credits}¢`
                        }
                        boxed
                    >
                        {host.options.length ? (
                            <Parts
                                rows={[
                                    { ...skip, name: "Add nothing" },
                                    ...host.options,
                                ]}
                                name="fit"
                                value={picked.fit}
                                disabled={disabled}
                                onChange={(key) => change({ fit: key })}
                            />
                        ) : (
                            <Text variant="body">
                                No compatible fittings are available.
                            </Text>
                        )}
                        {tooExpensive && (
                            <Text variant="body">
                                The gang has too few credits for this purchase.
                            </Text>
                        )}
                        {over && (
                            <CheckboxCard
                                label="Continue above the fitting limit"
                                description={`This leaves ${count} fittings on ${host.name}. The usual limit is ${options.maximum}.`}
                                checked={picked.override}
                                disabled={disabled}
                                onCheckedChange={(checked) =>
                                    change({ override: !!checked })
                                }
                            />
                        )}
                    </FormSection>
                </>
            )}
        </Stack>
    );
}
