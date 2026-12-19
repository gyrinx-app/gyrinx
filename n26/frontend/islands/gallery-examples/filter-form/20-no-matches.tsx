import { FilterChoice, FilterForm, Stack, StatusText, Text } from "../../../ui";
// Only the gallery needs this wrapper. In the app Django restores the applied filters.
import { FilterPreview } from "../FilterPreview";

const battles = [
    { name: "Stand-off", gangs: ["Ashen Choir", "Iron Saints"] },
    { name: "Ambush", gangs: ["Rust Knives", "Iron Saints"] },
];

function results(applied: URLSearchParams) {
    const gang = applied.get("gang") ?? "";
    const sort = applied.get("sort") ?? "";
    const matches = battles.filter(
        (battle) => !gang || battle.gangs.includes(gang),
    );
    if (sort === "name") matches.sort((a, b) => a.name.localeCompare(b.name));

    return (
        <Stack spacing="roomy">
            <FilterForm
                action="."
                clearHref={gang || sort ? "." : undefined}
                summary={`${matches.length} of ${battles.length} battles`}
            >
                <FilterChoice
                    field={{
                        id: "battle-sort",
                        name: "sort",
                        label: "Sort by",
                        value: sort,
                        options: [
                            { value: "", label: "Date, newest first" },
                            { value: "name", label: "Scenario, A to Z" },
                        ],
                    }}
                />
                <FilterChoice
                    field={{
                        id: "battle-gang",
                        name: "gang",
                        label: "Gang",
                        value: gang,
                        blank: "All gangs",
                        options: [
                            "Ashen Choir",
                            "Iron Saints",
                            "Rust Knives",
                            "Night Runners",
                        ].map((label) => ({ label, value: label })),
                    }}
                />
            </FilterForm>
            {matches.length ? (
                <Stack as="ul" spacing="tight">
                    {matches.map(({ name, gangs }) => (
                        <li key={name}>
                            <Text variant="small">
                                {name} · {gangs.join(" vs ")}
                            </Text>
                        </li>
                    ))}
                </Stack>
            ) : (
                <StatusText>No battles match these filters.</StatusText>
            )}
        </Stack>
    );
}

export default function Example() {
    return (
        <FilterPreview initial="gang=Night+Runners">{results}</FilterPreview>
    );
}
