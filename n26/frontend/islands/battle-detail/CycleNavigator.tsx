import { useEffect, useState } from "react";
import {
    Text,
    Alert,
    Badge,
    Button,
    FieldErrors,
    Icon,
    LiveRegion,
    Stack,
} from "../../ui";

export type CycleChoice = {
    value: Record<string, string | number>;
    order: number;
    name: string;
    phase: string;
    label: string;
    startsOn: string | null;
    endsOn: string | null;
    hint: string;
    isCurrent: boolean;
};
export type CycleOptions = {
    configured: boolean;
    current: string;
    currentValue: CycleChoice["value"] | null;
    matchingValue?: CycleChoice["value"] | null;
    lastOrder: number;
    adjacent?: { anchor: number; previous: number | null; next: number | null };
    choices: CycleChoice[];
    previous: number | null;
    next: number | null;
};
const key = (choice: CycleChoice) => JSON.stringify(choice.value);
const dateLabel = (value: string) =>
    new Intl.DateTimeFormat("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
    }).format(new Date(`${value}T00:00:00Z`));

export async function readCycleOptions(
    href: string,
    query: Record<string, string>,
    signal?: AbortSignal,
): Promise<CycleOptions> {
    const response = await fetch(`${href}?${new URLSearchParams(query)}`, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        signal,
    });
    if (
        !response.ok ||
        !response.headers.get("content-type")?.includes("application/json")
    )
        throw new Error();
    const data = await response.json();
    if (
        !data ||
        !Array.isArray(data.choices) ||
        typeof data.current !== "string"
    )
        throw new Error();
    return data;
}

export function CycleNavigator({
    initial,
    value,
    onChange,
    readUrl,
    errors = [],
    onBusyChange,
    onResetToMatch,
    matching = false,
    matchNotice,
}: {
    initial: CycleOptions;
    value: string;
    onChange: (value: string) => void;
    readUrl: string;
    errors?: string[];
    onBusyChange?: (busy: boolean) => void;
    onResetToMatch?: () => void;
    matching?: boolean;
    matchNotice?: string;
}) {
    const [options, setOptions] = useState(initial);
    const [moving, setMoving] = useState<number | null>(null);
    const [error, setError] = useState("");
    const selected = options.choices.find((choice) => key(choice) === value);
    const unassigned = !value || value === "null";
    const missing = !unassigned && !selected;
    useEffect(() => {
        onBusyChange?.(moving !== null);
        return () => onBusyChange?.(false);
    }, [moving, onBusyChange]);
    useEffect(() => {
        if (!missing) return;
        const controller = new AbortController();
        setError("");
        void readCycleOptions(readUrl, { selected: value }, controller.signal)
            .then((data) => {
                if (!controller.signal.aborted) setOptions(data);
            })
            .catch(() => {
                if (!controller.signal.aborted)
                    setError("The cycle could not be loaded. Try again.");
            });
        return () => controller.abort();
    }, [readUrl, value, missing]);

    const neighbour = (data: CycleOptions, direction: number) =>
        data.adjacent && data.adjacent.anchor === selected?.order
            ? data.adjacent[direction < 0 ? "previous" : "next"]
            : selected
              ? selected.order + direction
              : null;

    async function move(direction: number) {
        if (moving !== null) return;
        if (!selected) {
            const first =
                options.choices.find((choice) => choice.isCurrent) ??
                options.choices[0];
            if (first) onChange(key(first));
            return;
        }
        const order = neighbour(options, direction);
        if (order === null) return;
        const available = options.choices.find(
            (choice) => choice.order === order,
        );
        if (available) {
            onChange(key(available));
            return;
        }
        setMoving(direction);
        setError("");
        try {
            const updated = await readCycleOptions(readUrl, {
                selected: value,
            });
            const nextOrder = neighbour(updated, direction);
            setOptions(updated);
            if (nextOrder === null) return;
            const next = updated.choices.find(
                (choice) => choice.order === nextOrder,
            );
            if (!next) throw new Error();
            onChange(key(next));
        } catch {
            setError("The cycle could not be loaded. Try again.");
        } finally {
            setMoving(null);
        }
    }
    return (
        <Stack
            as="fieldset"
            spacing="compact"
            id="battle-cycle"
            tabIndex={-1}
            aria-invalid={errors.length ? true : undefined}
            aria-describedby={errors.length ? "battle-cycle-errors" : undefined}
            aria-label="Campaign cycle"
            aria-busy={matching}
            disabled={matching}
        >
            <Text as="legend" variant="emphasis" className="mb-2">
                Campaign cycle
            </Text>
            <div className="grid h-48 grid-rows-[1fr_auto] gap-2">
                <div className="flex min-h-0 flex-1 items-center gap-3">
                    <Button
                        size="sm"
                        variant="ghost"
                        aria-label="Previous cycle"
                        className="min-h-11 shrink-0"
                        busy={moving === -1}
                        disabled={
                            !selected ||
                            neighbour(options, -1) === null ||
                            selected.order <= 1 ||
                            moving !== null
                        }
                        onClick={() => void move(-1)}
                    >
                        <Icon
                            name="chevron-right"
                            className="size-4 rotate-180"
                        />
                    </Button>
                    <LiveRegion
                        className={`h-full min-w-0 flex-1 overflow-y-auto rounded-control border p-2 text-center ${selected?.isCurrent ? "border-accent bg-accent/5" : "border-box-border"}`}
                        aria-atomic="true"
                    >
                        <div className="mb-1 h-6">
                            {selected?.isCurrent && (
                                <Badge>Current cycle</Badge>
                            )}
                        </div>
                        <Text variant="section">
                            {selected?.name ??
                                (unassigned
                                    ? "No cycle selected"
                                    : "Selected cycle")}
                        </Text>
                        {selected && (
                            <Text variant="supporting">{selected.phase}</Text>
                        )}
                        {selected && (
                            <Text variant="small" className="mt-1">
                                {!selected.startsOn && !selected.endsOn ? (
                                    "Dates not set"
                                ) : (
                                    <>
                                        <span
                                            className={
                                                selected.startsOn &&
                                                selected.endsOn
                                                    ? undefined
                                                    : "block"
                                            }
                                        >
                                            {selected.startsOn ? (
                                                <>
                                                    <span className="sr-only">
                                                        Start date:
                                                    </span>
                                                    <time
                                                        dateTime={
                                                            selected.startsOn
                                                        }
                                                    >
                                                        {dateLabel(
                                                            selected.startsOn,
                                                        )}
                                                    </time>
                                                </>
                                            ) : (
                                                "Start date not set"
                                            )}
                                        </span>
                                        {selected.startsOn &&
                                            selected.endsOn &&
                                            " – "}
                                        <span
                                            className={
                                                selected.startsOn &&
                                                selected.endsOn
                                                    ? undefined
                                                    : "block"
                                            }
                                        >
                                            {selected.endsOn ? (
                                                <>
                                                    <span className="sr-only">
                                                        End date:
                                                    </span>
                                                    <time
                                                        dateTime={
                                                            selected.endsOn
                                                        }
                                                    >
                                                        {dateLabel(
                                                            selected.endsOn,
                                                        )}
                                                    </time>
                                                </>
                                            ) : (
                                                "End date not set"
                                            )}
                                        </span>
                                    </>
                                )}
                            </Text>
                        )}
                    </LiveRegion>
                    <Button
                        size="sm"
                        variant="ghost"
                        aria-label="Next cycle"
                        className="min-h-11 shrink-0"
                        busy={moving === 1}
                        disabled={
                            (selected
                                ? neighbour(options, 1) === null ||
                                  selected.order >= options.lastOrder
                                : !options.choices.length) || moving !== null
                        }
                        onClick={() => void move(1)}
                    >
                        <Icon name="chevron-right" />
                    </Button>
                </div>
                <div className="grid min-h-11 shrink-0 grid-flow-col auto-cols-fr items-center gap-2 sm:flex sm:justify-end">
                    {onResetToMatch && (
                        <Button
                            size="sm"
                            disabled={moving !== null}
                            className="min-w-0 whitespace-normal"
                            onClick={onResetToMatch}
                        >
                            Reset to matching cycle
                        </Button>
                    )}
                    {!selected?.isCurrent && options.currentValue && (
                        <Button
                            size="sm"
                            variant="default"
                            disabled={moving !== null}
                            className="min-w-0 whitespace-normal"
                            onClick={() =>
                                onChange(JSON.stringify(options.currentValue))
                            }
                        >
                            Return to current cycle
                        </Button>
                    )}
                    {!unassigned && (
                        <Button
                            size="sm"
                            variant="ghost"
                            disabled={moving !== null}
                            className="min-w-0 whitespace-normal"
                            onClick={() => onChange("null")}
                        >
                            Leave unassigned
                        </Button>
                    )}
                </div>
            </div>
            <LiveRegion
                variant="small"
                className="h-16 overflow-y-auto space-y-1"
            >
                <FieldErrors id="battle-cycle-errors" errors={errors} />
                {matching ? (
                    <p>Checking the battle date…</p>
                ) : (
                    matchNotice && <p>{matchNotice}</p>
                )}
                {selected?.hint && <p>{selected.hint}</p>}
                {error && (
                    <Alert tone="error" dismissible={false}>
                        {error}
                    </Alert>
                )}
            </LiveRegion>
        </Stack>
    );
}
