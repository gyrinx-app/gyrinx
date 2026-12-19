import { useState } from "react";
import { SearchBar, Stack, StatusText, Text } from "../../../ui";

const fighters = ["Mara", "Vex", "Yolanda"];

export default function Example() {
    const [query, setQuery] = useState("");
    const term = query.trim().toLowerCase();
    const matches = fighters.filter((name) =>
        name.toLowerCase().includes(term),
    );

    return (
        <Stack spacing="compact">
            <SearchBar
                label="Filter fighters"
                value={query}
                onChange={setQuery}
            />
            {matches.length ? (
                <Stack as="ul" spacing="tight">
                    {matches.map((name) => (
                        <li key={name}>
                            <Text variant="small">{name}</Text>
                        </li>
                    ))}
                </Stack>
            ) : (
                <StatusText>No fighters match.</StatusText>
            )}
        </Stack>
    );
}
