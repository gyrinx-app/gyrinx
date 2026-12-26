import { Checkbox, Field, Stack, StatusText, Text } from "../../ui";
import { object } from "./sheet";

export type Queue = Record<string, "delete" | "refund">;
type Amount = [number, number];
type Removal = {
    id: string;
    kind: "refund" | "delete";
    models: string[];
    leaving: string[];
    staying: string[];
    gear: string[];
    fixed: string[];
    retained: string[];
    purchase: string;
    returned: Amount;
    withStash: Amount;
};
export type Preview = { rows: Removal[]; confirmation: string };

export function removalParams(queue: Queue) {
    const params = new URLSearchParams();
    for (const [id, kind] of Object.entries(queue)) params.append(kind, id);
    return params;
}

export function validPreview(data: unknown, queue: Queue): data is Preview {
    if (
        !object(data) ||
        typeof data.confirmation !== "string" ||
        !data.confirmation ||
        !Array.isArray(data.rows)
    )
        return false;
    const ids = new Set(Object.keys(queue));
    return (
        data.rows.length === ids.size &&
        data.rows.every(
            (row) =>
                object(row) &&
                typeof row.id === "string" &&
                ids.delete(row.id) &&
                queue[row.id] === row.kind &&
                typeof row.purchase === "string" &&
                [
                    row.models,
                    row.leaving,
                    row.staying,
                    row.gear,
                    row.fixed,
                    row.retained,
                ].every(
                    (names) =>
                        Array.isArray(names) &&
                        names.every((name) => typeof name === "string"),
                ) &&
                [row.returned, row.withStash].every(
                    (value) =>
                        Array.isArray(value) &&
                        value.length === 2 &&
                        value.every(Number.isSafeInteger),
                ),
        )
    );
}

export function recoveredReview({
    body,
    labels,
}: {
    body: URLSearchParams;
    labels: URLSearchParams;
}) {
    const queue: Queue = {};
    for (const kind of ["refund", "delete"] as const)
        for (const id of body.getAll(kind)) queue[id] = kind;
    try {
        const data: unknown = JSON.parse(labels.get("review") ?? "null");
        if (
            validPreview(data, queue) &&
            data.confirmation === body.get("confirmation")
        )
            return data;
    } catch {
        // The original command is still available if its display data is lost.
    }
}

function refund([credits, points]: Amount) {
    return [credits ? `${credits}¢` : "", points ? `${points} TP` : ""]
        .filter(Boolean)
        .join(" and ");
}

const receiptLine = "flex items-baseline justify-between gap-3";
const receiptAmount = "shrink-0 max-w-1/2 text-right tabular-nums";

export function DepartureReview({
    preview,
    disabled,
    stash,
    onStash,
}: {
    preview: Preview;
    disabled: boolean;
    stash: string[];
    onStash: (ids: string[]) => void;
}) {
    const total: Amount = [0, 0];
    for (const row of preview.rows) {
        const [credits, points] = stash.includes(row.id)
            ? row.withStash
            : row.returned;
        total[0] += credits;
        total[1] += points;
    }
    return (
        <Stack as="fieldset" disabled={disabled}>
            <Text variant="body">
                These models will leave the gang. You can’t undo this.
            </Text>
            <div className="divide-y divide-box-border border-y border-box-border">
                {preview.rows.map((row) => {
                    const keep = stash.includes(row.id);
                    const names = keep ? row.leaving : row.models;
                    const amount = refund(keep ? row.withStash : row.returned);
                    const removed = [
                        ...row.fixed,
                        ...(keep ? [] : [...row.gear, ...row.retained]),
                    ];
                    return (
                        <div className="py-3" key={row.id}>
                            <Stack spacing="tight">
                                <Text variant="small" className={receiptLine}>
                                    <strong className="min-w-0 wrap-anywhere">
                                        {row.kind === "refund"
                                            ? "Refund"
                                            : "Delete"}{" "}
                                        {names.join(", ")}
                                    </strong>
                                    <span className={receiptAmount}>
                                        {amount || "No refund"}
                                    </span>
                                </Text>
                                {row.purchase && (
                                    <Text variant="supporting">
                                        Removes {row.purchase}.
                                    </Text>
                                )}
                                {removed.length > 0 && (
                                    <Text variant="supporting">
                                        Leaves with {removed.join(", ")}.
                                    </Text>
                                )}
                                {keep && row.staying.length > 0 && (
                                    <Text variant="supporting">
                                        {row.staying.join(", ")} will stay in
                                        the gang.
                                    </Text>
                                )}
                                {row.gear.length > 0 && (
                                    <Field
                                        variant="toggle"
                                        htmlFor={"stash-" + row.id}
                                        label={
                                            "Move " +
                                            row.gear.join(", ") +
                                            " to the stash"
                                        }
                                    >
                                        <Checkbox
                                            id={"stash-" + row.id}
                                            checked={keep}
                                            onChange={() =>
                                                onStash(
                                                    keep
                                                        ? stash.filter(
                                                              (id) =>
                                                                  id !== row.id,
                                                          )
                                                        : [...stash, row.id],
                                                )
                                            }
                                        />
                                    </Field>
                                )}
                            </Stack>
                        </div>
                    );
                })}
            </div>
            {preview.rows.length > 1 && refund(total) && (
                <StatusText variant="body" className={receiptLine}>
                    <strong>Total refund</strong>
                    <strong className={receiptAmount}>{refund(total)}</strong>
                </StatusText>
            )}
        </Stack>
    );
}
