import { useState } from "react";
import { DiceFields } from "../../action-workflow/DiceEntry";
import {
    Button,
    Field,
    InlineGroup,
    NativeSelect,
    Stack,
    Text,
} from "../../ui";
import type { Controls } from "./FighterRows";

type Target = { id: string; name: string; price: number; items: string[] };
export type Deferred =
    | { kind: "reminder" }
    | {
          kind: "secondment";
          targets: Target[];
          manual: string;
          multiple?: boolean;
          coveredBy?: string;
      };

type Props = Pick<Controls, "pending" | "submit"> & {
    check: { key: string; revision: string; name: string; fighter: string };
    task: Deferred;
};

export function DeferredDecision({ check, task, pending, submit }: Props) {
    const [mode, setMode] = useState("");
    const [target, setTarget] = useState("");
    const [faces, setFaces] = useState<number[]>([]);
    const disabled = pending !== null;
    const manual =
        task.kind === "reminder"
            ? "Resolve this action on the tabletop."
            : task.manual;
    const choices = task.kind === "secondment" ? task.targets : [];
    const death = faces[0] === 6;
    const count = death ? 2 : 3;
    const selected = choices.find((row) => row.id === target);
    function save(method: string) {
        submit(check.key, {
            command: "decide",
            key: check.key,
            revision: check.revision,
            mode: method,
            target: method === "record" ? target : "",
            faces: JSON.stringify(
                method === "record" ? faces.slice(0, count) : [],
            ),
        });
    }
    function risk(row: Target) {
        return (
            row.name +
            " · " +
            row.price +
            "¢" +
            (row.items.length ? " · " + row.items.join(", ") : "")
        );
    }
    return (
        <Stack spacing="tight">
            <Text variant="strong">
                {check.name} · {check.fighter}
            </Text>
            {task.kind === "secondment" && task.multiple && (
                <Text variant="supporting">
                    The gang lost more than once with this delegation. Check
                    with the arbitrator how many secondments apply.
                </Text>
            )}
            {manual ? (
                <>
                    <Text variant="supporting">{manual}</Text>
                    <InlineGroup>
                        <Button
                            disabled={disabled}
                            size="sm"
                            onClick={() => save("done")}
                        >
                            Mark complete
                        </Button>
                    </InlineGroup>
                </>
            ) : (
                <>
                    <Text variant="supporting">
                        Draw an active Ganger or Prospect at random and roll D66
                        for their Lasting Injury. A survivor gains D6 XP. On
                        61–66 the fighter dies, loses their equipment and the
                        gang receives their price.
                    </Text>
                    {mode === "roll" &&
                        choices.map((row) => (
                            <Text variant="small" key={row.id}>
                                {risk(row)}
                            </Text>
                        ))}
                    {mode === "record" && (
                        <>
                            <Field
                                label="Fighter drawn"
                                htmlFor={check.key + "-target"}
                            >
                                <NativeSelect
                                    id={check.key + "-target"}
                                    controlSize="lg"
                                    value={target}
                                    disabled={disabled}
                                    onChange={(e) => setTarget(e.target.value)}
                                >
                                    <option value="">Choose a fighter</option>
                                    {choices.map((row) => (
                                        <option value={row.id} key={row.id}>
                                            {row.name}
                                        </option>
                                    ))}
                                </NativeSelect>
                            </Field>
                            <DiceFields
                                dice="D66"
                                label="Lasting Injury"
                                row={faces.slice(0, 2)}
                                change={(pair) =>
                                    setFaces(
                                        pair[0] === 6
                                            ? pair
                                            : [...pair, ...faces.slice(2)],
                                    )
                                }
                                disabled={disabled}
                            />
                            {!death && (
                                <DiceFields
                                    dice="D6"
                                    label="XP (D6)"
                                    row={faces.slice(2)}
                                    change={([xp]) =>
                                        setFaces([
                                            faces[0] || 0,
                                            faces[1] || 0,
                                            xp,
                                        ])
                                    }
                                    disabled={disabled}
                                />
                            )}
                            {death && !!faces[1] && selected && (
                                <Stack spacing="tight">
                                    <Text variant="body">
                                        {faces[1] !== 6 &&
                                            `6${faces[1]} counts as 66. `}
                                        {selected.name} dies and the gang
                                        receives {selected.price}¢.
                                    </Text>
                                    {selected.items.length > 0 && (
                                        <Text variant="supporting">
                                            Equipment lost ·{" "}
                                            {selected.items.join(", ")}
                                        </Text>
                                    )}
                                </Stack>
                            )}
                        </>
                    )}
                    <InlineGroup variant="stretch">
                        {!mode ? (
                            <>
                                <Button
                                    disabled={disabled}
                                    size="sm"
                                    onClick={() => setMode("roll")}
                                >
                                    Roll in Gyrinx
                                </Button>
                                <Button
                                    disabled={disabled}
                                    size="sm"
                                    onClick={() => setMode("record")}
                                >
                                    Record my draw and rolls
                                </Button>
                            </>
                        ) : (
                            <>
                                <Button
                                    disabled={
                                        disabled ||
                                        (mode === "record" &&
                                            (!target ||
                                                faces.filter(Boolean).length !==
                                                    count))
                                    }
                                    size="sm"
                                    variant="primary"
                                    onClick={() => save(mode)}
                                >
                                    {mode === "roll"
                                        ? "Draw, roll and apply"
                                        : "Apply result"}
                                </Button>
                                <Button
                                    disabled={disabled}
                                    size="sm"
                                    onClick={() => setMode("")}
                                >
                                    Cancel
                                </Button>
                            </>
                        )}
                    </InlineGroup>
                </>
            )}
            {task.kind === "secondment" && task.coveredBy && !mode && (
                <InlineGroup>
                    <Button
                        disabled={disabled}
                        size="sm"
                        onClick={() => save("covered")}
                    >
                        Count the earlier secondment for this loss
                    </Button>
                </InlineGroup>
            )}
        </Stack>
    );
}
