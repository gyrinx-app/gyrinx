import { FighterTexture } from "../pixel-texture";
import { useState, type ReactNode } from "react";
import {
    ButtonLink,
    IndicatorDot,
    Icon,
    ModelCardBody,
    RichText,
    Tabs,
    Text,
    type ModelPreviewProps,
    type RichTextNode,
} from "./index";

type Prose = {
    written: boolean;
    content: RichTextNode[];
    editHref: string;
};

export type ModelCardTabsProps = {
    card: ModelPreviewProps;
    lore: Prose;
    notes: Prose;
    actions?: ReactNode;
    onPanelChange?: (panel: "card" | "lore" | "notes") => void;
    initialPanel?: "card" | "lore" | "notes";
};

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
                <div className="mt-2">
                    <ButtonLink href={prose.editHref} variant="ghost" size="xs">
                        <Icon
                            name="pencil"
                            className="size-3"
                            strokeWidth={2}
                        />
                        Edit
                    </ButtonLink>
                </div>
            )}
        </section>
    );
}

export function ModelCardTabs({
    card,
    lore,
    notes,
    actions,
    onPanelChange,
    initialPanel = "card",
}: ModelCardTabsProps) {
    const [selected, setSelected] = useState<string>(initialPanel);

    return (
        <div className="n26-model-card-panel-tabs">
            <Tabs
                label={`${card.name} card panels`}
                variant="inset"
                stripBackground={<FighterTexture part="tabs" />}
                actions={actions}
                value={selected}
                onChange={(panel) => {
                    setSelected(panel);
                    if (
                        panel === "card" ||
                        panel === "lore" ||
                        panel === "notes"
                    )
                        onPanelChange?.(panel);
                }}
                tabs={[
                    {
                        id: "card",
                        label: "Card",
                        content: <ModelCardBody {...card} />,
                    },
                    {
                        id: "lore",
                        label: "Lore",
                        icon: lore.written && <IndicatorDot />,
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
                        icon: notes.written && <IndicatorDot />,
                        content: (
                            <ProsePanel prose={notes} empty="No notes yet." />
                        ),
                    },
                ]}
            />
            <FighterTexture part="body" />
        </div>
    );
}
