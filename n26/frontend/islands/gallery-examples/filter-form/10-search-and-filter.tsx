import { FilterChoice, FilterForm, Stack, StatusText, Text } from "../../../ui";
// Only the gallery needs this wrapper. In the app Django restores the applied filters.
import { FilterPreview } from "../FilterPreview";

const history = [
    { action: "hire", text: "Hired Mara" },
    { action: "equip", text: "Gave a laspistol to Mara" },
    { action: "hire", text: "Hired Kestrel" },
];

function results(applied: URLSearchParams) {
    const query = applied.get("q") ?? "";
    const kind = applied.get("kind") ?? "";
    const model = applied.get("model") ?? "";
    const narrowed = query || kind || model;
    const matches = history.filter(
        (entry) =>
            (!kind || entry.action === kind) &&
            entry.text.includes(model) &&
            entry.text.toLowerCase().includes(query.trim().toLowerCase()),
    );

    return (
        <Stack spacing="roomy">
            <FilterForm
                action="."
                search={{ label: "Search history", value: query }}
                clearHref={narrowed ? "." : undefined}
                summary={
                    narrowed
                        ? `${matches.length} of ${history.length} acts`
                        : undefined
                }
            >
                <FilterChoice
                    field={{
                        id: "history-action",
                        name: "kind",
                        label: "Action type",
                        value: kind,
                        blank: "All action types",
                        options: [
                            { value: "hire", label: "Hired" },
                            { value: "equip", label: "Equipped" },
                        ],
                    }}
                />
                <FilterChoice
                    field={{
                        id: "history-model",
                        name: "model",
                        label: "Model",
                        value: model,
                        blank: "Any model",
                        options: ["Mara", "Kestrel"].map((label) => ({
                            label,
                            value: label,
                        })),
                    }}
                />
            </FilterForm>
            {matches.length ? (
                <Stack as="ul" spacing="tight">
                    {matches.map(({ text }) => (
                        <li key={text}>
                            <Text variant="small">{text}</Text>
                        </li>
                    ))}
                </Stack>
            ) : (
                <StatusText>No activity matches these filters.</StatusText>
            )}
        </Stack>
    );
}

export default function Example() {
    return <FilterPreview>{results}</FilterPreview>;
}
