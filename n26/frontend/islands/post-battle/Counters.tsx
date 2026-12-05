import { Text, Button, Input, Table } from "../../ui";
import type { Counter } from "./types";
import { value } from "./types";
import type { Draft } from "./useReportDraft";
function signed(value: number) {
    return value > 0 ? `+${value}` : String(value);
}
export function Counters({
    rows,
    effects,
    steps,
    form,
}: {
    rows: Counter[];
    effects: boolean;
    steps: boolean;
    form: Draft;
}) {
    return (
        <Table density="compact">
            <thead>
                <tr>
                    <th scope="col" className="py-2 pr-4">
                        Counter
                    </th>
                    <th scope="col" className="py-2 pr-4">
                        Change
                    </th>
                    <th
                        scope="col"
                        className="hidden py-2 pr-4 text-right sm:table-cell"
                    >
                        Before
                    </th>
                    {effects && (
                        <th scope="col" className="py-2 pr-4 text-right">
                            From results
                        </th>
                    )}
                    <th scope="col" className="py-2 text-right">
                        After
                    </th>
                </tr>
            </thead>
            <tbody>
                {rows.map((row, index) => {
                    const entered = value(form, row.prefix);
                    const number = Number(entered || 0);
                    const after = Number.isInteger(number)
                        ? Math.max(0, row.base + number)
                        : "—";
                    const step = (amount: number) => {
                        if (Number.isInteger(number))
                            form.change(
                                row.prefix,
                                String(
                                    Math.max(
                                        -row.limit,
                                        Math.min(row.limit, number + amount),
                                    ),
                                ),
                            );
                    };
                    return (
                        <tr key={row.id || `new-${index}`}>
                            <th scope="row" className="py-2 pr-4 text-left">
                                {row.editable ? (
                                    <label htmlFor={row.prefix}>
                                        {row.name}
                                    </label>
                                ) : (
                                    row.name
                                )}
                                <Text
                                    as="small"
                                    variant="caption"
                                    className="block tabular-nums sm:hidden"
                                >
                                    Before {row.before}
                                </Text>
                            </th>
                            <td className="py-2 pr-4">
                                {row.editable ? (
                                    <div className="flex items-center gap-1">
                                        {steps && (
                                            <Button
                                                size="sm"
                                                aria-label={row.minusLabel}
                                                disabled={
                                                    !Number.isInteger(number) ||
                                                    Number(after) <= 0 ||
                                                    number <= -row.limit
                                                }
                                                onClick={() => step(-1)}
                                            >
                                                −1
                                            </Button>
                                        )}
                                        <div className="w-16 sm:w-20">
                                            <Input
                                                id={row.prefix}
                                                name={row.prefix}
                                                type="number"
                                                step="1"
                                                value={entered}
                                                placeholder="0"
                                                aria-describedby={`${row.prefix}-after`}
                                                onChange={(event) =>
                                                    form.change(
                                                        row.prefix,
                                                        event.currentTarget
                                                            .value,
                                                    )
                                                }
                                            />
                                        </div>
                                        {steps && (
                                            <Button
                                                size="sm"
                                                aria-label={row.plusLabel}
                                                disabled={
                                                    !Number.isInteger(number) ||
                                                    number >= row.limit
                                                }
                                                onClick={() => step(1)}
                                            >
                                                +1
                                            </Button>
                                        )}
                                    </div>
                                ) : (
                                    <Text as="span" variant="muted">
                                        New
                                    </Text>
                                )}
                            </td>
                            <td className="hidden py-2 pr-4 text-right tabular-nums sm:table-cell">
                                {row.before}
                            </td>
                            {effects && (
                                <td className="py-2 pr-4 text-right tabular-nums">
                                    {signed(row.fromResults)}
                                </td>
                            )}
                            <td
                                id={`${row.prefix}-after`}
                                className="py-2 text-right tabular-nums"
                            >
                                <Text as="span" variant="strong">
                                    {row.editable ? after : row.after}
                                </Text>
                            </td>
                        </tr>
                    );
                })}
            </tbody>
        </Table>
    );
}
