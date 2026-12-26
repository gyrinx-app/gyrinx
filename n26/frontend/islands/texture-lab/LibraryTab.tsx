import { useMemo } from "react";
import {
    Button,
    Divider,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
    type Member,
} from "../../ui";
import { PixelTexture } from "../../pixel-texture";
import { Editor } from "./controls";
import {
    assign,
    elements,
    emptyLibrary,
    isChanged,
    isSaved,
    isUsed,
    kinds,
    none,
    presetFor,
    type Element,
    type Kind,
    type Lab,
    type Tab,
} from "./lab";
import { PresetChoice } from "./presets";
import {
    ButtonSample,
    CardSamples,
    FigureSample,
    FramedDivider,
    FramedPanel,
    frameLook,
    lookFor,
    PanelSample,
    StashText,
} from "./samples";
import type { ChangeLab } from "./TextureLab";

const groups: { heading: string; elements: [Element, string][] }[] = [
    {
        heading: "Buttons",
        elements: [
            ["primary", "Primary button"],
            ["secondary", "Default button"],
        ],
    },
    {
        heading: "Fighter cards",
        elements: [
            ["header", "Card header"],
            ["body", "Card body"],
        ],
    },
    { heading: "Panels", elements: [["panel", "Panel"]] },
    {
        heading: "Figures and dividers",
        elements: [
            ["figure", "Figure"],
            ["divider", "Divider"],
        ],
    },
    { heading: "Page", elements: [["page", "Page background"]] },
];
const tabFor: Record<Kind, Tab> = {
    texture: "textures",
    edge: "edges",
    frame: "frames",
};

/** Choose a preset for each part of the app and see them together. */
export function LibraryTab({
    lab,
    change,
    fighters,
}: {
    lab: Lab;
    change: ChangeLab;
    fighters: Member[];
}) {
    const { library, seed } = lab;
    const looks = useMemo(() => {
        const look = (element: Element) =>
            lookFor(
                lab,
                lab.library[element].texture,
                lab.library[element].edge,
            );
        const frame = (element: Element) => {
            const value = presetFor(lab, "frame", lab.library[element].frame);
            return value && frameLook(lab, value);
        };
        return {
            page: look("page").texture,
            primary: look("primary"),
            secondary: look("secondary"),
            header: look("header"),
            body: look("body"),
            panel: look("panel"),
            panelFrame: frame("panel"),
            figure: frame("figure"),
            divider: frame("divider"),
        };
    }, [lab]);
    const waiting = kinds.filter((kind) => {
        const { from } = lab.drafts[kind];
        return (
            isSaved(lab, kind, from) &&
            isUsed(lab, kind, from) &&
            isChanged(lab, kind)
        );
    });

    return (
        <Editor
            heading="UI library"
            lead="Choose a preset for each part of the app and see them together. To change a preset itself, use the other tabs."
            actions={
                <Stack>
                    {waiting.map((kind) => (
                        <InlineGroup key={kind}>
                            <Text as="span" variant="small">
                                {lab.drafts[kind].from} has unsaved changes.
                                This page shows the saved version.
                            </Text>
                            <Button
                                size="xs"
                                onClick={() =>
                                    change((old) => ({
                                        ...old,
                                        tab: tabFor[kind],
                                    }))
                                }
                            >
                                Go to {kind}
                            </Button>
                        </InlineGroup>
                    ))}
                    <InlineGroup>
                        <Button
                            size="xs"
                            onClick={() =>
                                change(
                                    (old) => ({
                                        ...old,
                                        library: emptyLibrary,
                                    }),
                                    "You cleared the UI library.",
                                )
                            }
                        >
                            Clear all
                        </Button>
                    </InlineGroup>
                </Stack>
            }
            controls={groups.map(({ heading, elements: members }) => (
                <Stack as="section" key={heading}>
                    <SectionHeading level={3} variant="card">
                        {heading}
                    </SectionHeading>
                    {members.flatMap(([element, label]) =>
                        elements[element].map((kind) => (
                            <PresetChoice
                                key={element + kind}
                                id={`library-${element}-${kind}`}
                                label={
                                    element === "page"
                                        ? label
                                        : `${label} ${kind}`
                                }
                                kind={kind}
                                lab={lab}
                                value={library[element][kind]}
                                disabled={
                                    kind !== "frame" &&
                                    library[element].frame !== none
                                }
                                onChange={(ref) =>
                                    change((old) =>
                                        assign(old, element, kind, ref),
                                    )
                                }
                            />
                        )),
                    )}
                    {library.panel.frame !== none && heading === "Panels" && (
                        <Text variant="caption">
                            A frame brings its own texture and edge.
                        </Text>
                    )}
                </Stack>
            ))}
            preview={
                <div
                    className="n26-texture-host n26-library-page"
                    data-texture-surface={looks.page?.surface ?? "page"}
                    data-plain={!looks.page || undefined}
                    data-testid="library"
                >
                    {looks.page && (
                        <PixelTexture
                            seed={`${seed} page`}
                            recipe={looks.page.recipe}
                        />
                    )}
                    <Stack spacing="generous">
                        <div className="flex flex-wrap items-center justify-between gap-4">
                            <div>
                                <SectionHeading level={3} variant="prominent">
                                    The Ashen Spires
                                </SectionHeading>
                                <Text variant="small">Escher, 1,045¢</Text>
                            </div>
                            <FigureSample look={looks.figure} seed={seed} />
                        </div>
                        <InlineGroup variant="roomy">
                            <ButtonSample
                                look={looks.primary}
                                seed={seed}
                                variant="primary"
                            >
                                Hire fighter
                            </ButtonSample>
                            <ButtonSample
                                look={looks.primary}
                                seed={seed}
                                variant="primary"
                            >
                                Start battle
                            </ButtonSample>
                            <ButtonSample
                                look={looks.secondary}
                                seed={seed}
                                variant="default"
                            >
                                Edit gang
                            </ButtonSample>
                            <ButtonSample
                                look={looks.secondary}
                                seed={seed}
                                variant="default"
                            >
                                Print
                            </ButtonSample>
                        </InlineGroup>
                        {looks.panelFrame ? (
                            <FramedPanel look={looks.panelFrame} seed={seed}>
                                <StashText />
                            </FramedPanel>
                        ) : (
                            <PanelSample look={looks.panel} seed={seed}>
                                <StashText />
                            </PanelSample>
                        )}
                        {looks.divider ? (
                            <FramedDivider
                                recipe={looks.divider.recipe}
                                seed={seed}
                            />
                        ) : (
                            <Divider />
                        )}
                        <CardSamples
                            fighters={fighters}
                            header={looks.header}
                            body={looks.body}
                        />
                    </Stack>
                </div>
            }
        />
    );
}
