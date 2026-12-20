import { Card, SectionHeading, SectionNav, Text } from "../../../ui";

const items = [
    { id: "sheet-gangs", label: "Gangs", summary: "Ash Street and Iron Dogs" },
    {
        id: "sheet-battles",
        label: "Battles",
        summary: "Stand-off at Dust Falls",
    },
    { id: "sheet-players", label: "Players", summary: "Mara and Alex" },
];

export default function Example() {
    return (
        <div className="n26-section-page flex flex-col gap-4">
            <SectionNav label="Campaign sections" items={items} />
            {items.map(({ id, label, summary }) => (
                <section key={id} id={id} tabIndex={-1}>
                    <Card>
                        <SectionHeading level={2}>{label}</SectionHeading>
                        <Text variant="supporting">{summary}</Text>
                    </Card>
                </section>
            ))}
        </div>
    );
}
