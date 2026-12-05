import {
    ActionFacts,
    Button,
    FormActions,
    SectionHeading,
    Stack,
    type ActionFactsData,
} from "../../ui";

type Example = {
    name: string;
    facts: Pick<ActionFactsData, "outcome" | "reviewChoice"> &
        Partial<ActionFactsData>;
};

const randomSkill = {
    label: "",
    title: "Clamber",
    description: "",
    meta: "Rating +5¢",
    source: "From Random Primary skill",
    roll: 2,
};

const examples: Example[] = [
    {
        name: "Random skill",
        facts: {
            outcome: "Advancement",
            reviewChoice: randomSkill,
        },
    },
    {
        name: "Characteristic increase",
        facts: {
            outcome: "Advancement",
            reviewChoice: {
                label: "",
                title: "Cool",
                description: "Their Cool is improved by one.",
                meta: "Rating +10¢",
            },
        },
    },
    {
        name: "Equipment upgrade",
        facts: {
            outcome: "Augment a carried rig",
            show_outcome: true,
            outcome_description:
                "Raise the level of one carried item by one tier.",
            reviewChoice: {
                label: "Selection",
                title: "Hunting rig: Tier 1",
                description: "Their Strength is improved by one.",
                meta: "Model rating 100¢ → 120¢",
            },
            payments: [
                [
                    {
                        label: "Available",
                        value: "6 Kill Count",
                        sub: "",
                        ruled: false,
                        strong: false,
                    },
                    {
                        label: "This action",
                        value: "4 Kill Count",
                        sub: "",
                        ruled: false,
                        strong: false,
                    },
                    {
                        label: "Remaining",
                        value: "2 Kill Count",
                        sub: "",
                        ruled: true,
                        strong: true,
                    },
                ],
            ],
        },
    },
    {
        name: "Counter change",
        facts: {
            outcome: "Gain experience",
            show_outcome: true,
            reviewChoice: null,
            changes: [
                {
                    kind: "counter",
                    name: "XP",
                    before: 4,
                    after: 6,
                    removed_count: 0,
                    slot_type: "",
                },
            ],
        },
    },
];

function Sample({
    stage,
    example,
}: {
    stage: "review" | "done" | "undo";
    example: Example["facts"];
}) {
    return (
        <div className="flex min-w-0 flex-col justify-between gap-5">
            <ActionFacts
                facts={{
                    changes: [],
                    receipt: [],
                    ...example,
                    stage,
                    change_href:
                        stage === "review"
                            ? "#demo-review-and-completion"
                            : undefined,
                }}
                modelName="Mara"
                frozen={false}
                onNavigate={() => {}}
            />
            <FormActions>
                {stage === "review" && (
                    <Button type="button" variant="success">
                        Confirm
                    </Button>
                )}
                {stage === "done" && (
                    <Button type="button" variant="primary">
                        Done
                    </Button>
                )}
                {stage === "undo" && (
                    <Button type="button" variant="danger">
                        Undo advancement
                    </Button>
                )}
            </FormActions>
        </div>
    );
}

export function ActionFactsDemo({ undo }: { undo?: boolean }) {
    if (undo)
        return (
            <div className="grid w-full gap-6 md:grid-cols-2">
                <Sample stage="done" example={examples[0].facts} />
                <Sample stage="undo" example={examples[0].facts} />
            </div>
        );
    return (
        <Stack spacing="page">
            {examples.map(({ name, facts }) => (
                <Stack as="section" key={name} spacing="roomy">
                    <SectionHeading level={3} variant="strong">
                        {name}
                    </SectionHeading>
                    <div className="grid gap-6 md:grid-cols-2">
                        <Sample stage="review" example={facts} />
                        <Sample stage="done" example={facts} />
                    </div>
                </Stack>
            ))}
        </Stack>
    );
}
