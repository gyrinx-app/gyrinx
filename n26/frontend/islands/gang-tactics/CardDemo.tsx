import { useState, type CSSProperties } from "react";
import { Checkbox, Field, NativeSelect, Stack, Text } from "../../ui";
import { TacticCard, type Card } from "./TacticCard";

export function CardDemo({ colours }: { colours: string[] }) {
    const [colour, setColour] = useState("purple");
    const [long, setLong] = useState(false);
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
                className="grid gap-5 sm:grid-cols-2"
                style={
                    {
                        "--tactic-theme": `var(--color-${colour}-500)`,
                    } as CSSProperties
                }
            >
                <Sample card={{ ...card, pk: "gallery-plain" }} plain />
                <Sample card={card} />
            </div>
        </Stack>
    );
}

function Sample({ card, plain = false }: { card: Card; plain?: boolean }) {
    const [selected, setSelected] = useState(false);
    return (
        <Stack spacing="compact">
            <Text variant="small-emphasis">{plain ? "Plain" : "Textured"}</Text>
            <TacticCard
                card={card}
                plain={plain}
                selected={selected}
                printView={false}
                onToggle={() => setSelected(!selected)}
            />
        </Stack>
    );
}
