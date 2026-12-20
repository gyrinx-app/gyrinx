import { useContext, useState } from "react";
import {
    CardControlsContext,
    Link,
    ModelCardBody,
    RichText,
    Tabs,
    Text,
    type ModelPreviewProps,
    type RichTextNode,
} from "../../ui";

type Prose = {
    written: boolean;
    content: RichTextNode[];
    editHref: string;
};

export type ModelCardTabsProps = {
    card: ModelPreviewProps;
    lore: Prose;
    notes: Prose;
    csrfToken: string;
    initialPanel?: "card" | "lore" | "notes";
};

function WrittenMark() {
    return (
        <svg viewBox="0 0 24 24" fill="currentColor">
            <circle cx="12" cy="12" r="4" />
        </svg>
    );
}

function ProsePanel({ prose, empty }: { prose: Prose; empty: string }) {
    return (
        <section className="px-4 py-3">
            {prose.content.length > 0 ? (
                <RichText content={prose.content} />
            ) : (
                prose.editHref && (
                    <Text variant="supporting" className="mt-1">
                        {empty}
                    </Text>
                )
            )}
            {prose.editHref && (
                <Text as="div" variant="body" className="mt-2">
                    <Link href={prose.editHref} tone="muted">
                        Edit
                    </Link>
                </Text>
            )}
        </section>
    );
}

export function ModelCardTabs({
    card,
    lore,
    notes,
    csrfToken,
    initialPanel = "card",
}: ModelCardTabsProps) {
    const controls = useContext(CardControlsContext);
    const [selected, setSelected] = useState<string>(initialPanel);

    return (
        <div className="n26-model-card-panel-tabs">
            <Tabs
                label={`${card.name} card panels`}
                variant="segmented"
                fill
                size="sm"
                value={selected}
                onChange={setSelected}
                tabs={[
                    {
                        id: "card",
                        label: "Card",
                        content: (
                            <CardControlsContext.Provider
                                value={controls ?? { csrfToken, frozen: false }}
                            >
                                <ModelCardBody {...card} />
                            </CardControlsContext.Provider>
                        ),
                    },
                    {
                        id: "lore",
                        label: "Lore",
                        icon: lore.written && <WrittenMark />,
                        content: (
                            <ProsePanel
                                prose={lore}
                                empty="Nothing written yet."
                            />
                        ),
                    },
                    {
                        id: "notes",
                        label: "Notes",
                        icon: notes.written && <WrittenMark />,
                        content: (
                            <ProsePanel prose={notes} empty="No notes yet." />
                        ),
                    },
                ]}
            />
        </div>
    );
}
