import { useState, type CSSProperties } from "react";
import { Checkbox, Field, NativeSelect, Stack } from "../../ui";
import { TacticCard, type Card } from "./TacticCard";

export function CardDemo({ colours }: { colours: string[] }) {
    const [colour, setColour] = useState("purple");
    const [long, setLong] = useState(false);
    const [selected, setSelected] = useState(false);
    const card: Card = {
        pk: "gallery",
        name: long
            ? "An Unexpected Opportunity in the Underhive"
            : "Quick Trick",
        table_name: "Orlock",
        dice_label: "D6",
        roll: 2,
        reference: "Page 42 - Underhive Journal: Orlock",
        bonus: true,
        notes: "Hold for round two.",
        notes_content: ["Hold for round two."],
        notes_revision: 1,
        timing: "",
        effect: "",
        tableKey: "gallery",
    };
    return (
        <Stack>
            <Field label="Gang colour" htmlFor="sample-colour">
                <NativeSelect
                    id="sample-colour"
                    value={colour}
                    onChange={(event) => setColour(event.target.value)}
                >
                    {colours.map((item) => (
                        <option key={item} value={item}>
                            {item}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
            <label>
                <Checkbox
                    checked={long}
                    onChange={(event) => setLong(event.target.checked)}
                />{" "}
                Long name example
            </label>
            <div
                style={
                    {
                        "--tactic-theme": `var(--color-${colour}-500)`,
                    } as CSSProperties
                }
            >
                <TacticCard
                    card={card}
                    selected={selected}
                    printView={false}
                    onToggle={() => setSelected(!selected)}
                />
            </div>
        </Stack>
    );
}
