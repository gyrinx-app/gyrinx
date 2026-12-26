import { useState } from "react";
import {
    Button,
    Card,
    InlineGroup,
    NativeSelect,
    SectionHeading,
    Text,
} from "../../ui";
import type { Controls } from "./FighterRows";
import { DeferredDecision, type Deferred } from "./DeferredDecision";

type Check = {
    key: string;
    revision: string;
    fighter: string;
    name: string;
    dice: string;
    optional: boolean;
    deferred?: Deferred;
};
export type Checks = {
    pending: Check[];
    resolved: {
        name: string;
        fighter: string;
        result: string;
        faces: number[];
        credits: number;
    }[];
};
type Props = Pick<Controls, "pending" | "submit">;

function Decision({ check, pending, submit }: Props & { check: Check }) {
    const [record, setRecord] = useState(false);
    const [faces, setFaces] = useState<number[]>([]);
    const count = check.dice.startsWith("2") || check.dice === "d66" ? 2 : 1;
    const max = check.dice.endsWith("3") ? 3 : 6;
    const disabled = pending !== null;
    function save(mode: string) {
        submit(check.key, {
            command: "decide",
            key: check.key,
            revision: check.revision,
            mode,
            faces: JSON.stringify(mode === "record" ? faces : []),
        });
    }
    return (
        <div className="grid gap-2">
            <div>
                <strong>{check.fighter}</strong> · {check.name}{" "}
                {check.dice.toUpperCase()}
            </div>
            <InlineGroup>
                {record ? (
                    <>
                        {Array.from({ length: count }, (_, i) => (
                            <NativeSelect
                                key={i}
                                aria-label={check.fighter + " die " + (i + 1)}
                                controlSize="sm"
                                value={faces[i] || ""}
                                disabled={disabled}
                                onChange={(e) => {
                                    const next = faces.slice();
                                    next[i] = Number(e.target.value);
                                    setFaces(next);
                                }}
                            >
                                <option value="">Die {i + 1}</option>
                                {Array.from({ length: max }, (_, n) => (
                                    <option key={n} value={n + 1}>
                                        {n + 1}
                                    </option>
                                ))}
                            </NativeSelect>
                        ))}
                        <Button
                            size="sm"
                            variant="primary"
                            disabled={
                                disabled ||
                                faces.filter(Boolean).length !== count
                            }
                            onClick={() => save("record")}
                        >
                            Confirm result
                        </Button>
                        <Button
                            size="sm"
                            disabled={disabled}
                            onClick={() => setRecord(false)}
                        >
                            Cancel
                        </Button>
                    </>
                ) : (
                    <>
                        <Button
                            size="sm"
                            variant="primary"
                            disabled={disabled}
                            onClick={() => save("roll")}
                        >
                            {check.dice ? "Roll in Gyrinx" : "Apply result"}
                        </Button>
                        {check.dice && (
                            <Button
                                size="sm"
                                disabled={disabled}
                                onClick={() => setRecord(true)}
                            >
                                Record my roll
                            </Button>
                        )}
                        {check.optional && (
                            <Button
                                size="sm"
                                disabled={disabled}
                                onClick={() => save("skip")}
                            >
                                Skip
                            </Button>
                        )}
                    </>
                )}
            </InlineGroup>
        </div>
    );
}

export function BeforeActions({
    checks,
    ...controls
}: Props & { checks: Checks }) {
    if (!checks.pending.length && !checks.resolved.length) return null;
    return (
        <Card
            header={
                <SectionHeading level={2} variant="compact">
                    Before post-cycle actions
                </SectionHeading>
            }
        >
            <div className="grid gap-4">
                {checks.resolved.map((row, i) => (
                    <Text key={i} variant="supporting">
                        {row.fighter} · {row.name} ·{" "}
                        {row.faces.length ? row.faces.join(" + ") + " · " : ""}
                        {row.result}
                        {row.credits ? " · " + row.credits + "¢" : ""}
                    </Text>
                ))}
                {checks.pending.map((check) =>
                    check.deferred ? (
                        <DeferredDecision
                            key={check.revision}
                            task={check.deferred}
                            check={check}
                            {...controls}
                        />
                    ) : (
                        <Decision
                            key={check.revision}
                            check={check}
                            {...controls}
                        />
                    ),
                )}
            </div>
        </Card>
    );
}
