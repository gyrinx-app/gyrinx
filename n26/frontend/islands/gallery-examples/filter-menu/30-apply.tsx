import { useState } from "react";
import { FilterMenu, Stack, Text } from "../../../ui";

const houses = [
    { value: "goliath", label: "Goliath (HoC)" },
    { value: "escher", label: "Escher" },
    { value: "orlock", label: "Orlock" },
];

export default function Example() {
    const [applied, setApplied] = useState<string[] | null>(null);

    return (
        <Stack spacing="compact">
            <FilterMenu
                label="House"
                name="house"
                options={houses}
                onApply={setApplied}
            />
            <Text variant="small">
                Last applied:{" "}
                {applied ? `${applied.length} selected` : "nothing yet"}
            </Text>
        </Stack>
    );
}
