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
import { Editor, Slider } from "./controls";
import { adjustmentKeys, ranges } from "./settings";
import {
    adjust,
    applyAppCardTextures,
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

const labels = {
    strength: "Strength",
    contrast: "Contrast",
    fadeLength: "Fade length",
};

function TextureControls({
    lab,
    change,
    element,
    label,
}: {
    lab: Lab;
    change: ChangeLab;
    element: Element;
    label: string;
}) {
    const { texture, frame, adjustments } = lab.library[element];
    const preset = presetFor(lab, "texture", texture);
    if (!preset || frame !== none) return null;
    const { recipe } = preset;
    const name = label.toLowerCase();
    const summary = adjustmentKeys
        .flatMap((key) => {
            const value = adjustments?.[key];
            return value === undefined ? [] : [`${labels[key]} ${value}`];
        })
        .join(" · ");

    return (
        <details className="group">
            <Text
                as="summary"
                variant="small-emphasis"
                className="cursor-pointer py-1 focus-ring"
                aria-label={`Adjust texture for ${name}`}
            >
                Adjust texture
                {summary && (
                    <Text
                        as="span"
                        variant="caption"
                        className="block group-open:hidden"
                    >
                        {summary}
                    </Text>
                )}
            </Text>
            <Stack spacing="compact">
                {/* On narrow screens the main preview is above the controls. */}
                <div
                    className="n26-texture-members @min-[40rem]:hidden"
                    aria-hidden="true"
                >
                    <div
                        className={`n26-texture-host n26-texture-thumb ${element === "header" ? "n26-model-header" : ""} ${element === "primary" ? "bg-accent!" : ""}`}
                        data-texture-surface={preset.surface}
                    >
                        <PixelTexture
                            seed={lab.seed}
                            recipe={recipe}
                            {...adjustments}
                        />
                    </div>
                </div>
                {adjustmentKeys.map((key) =>
                    key === "fadeLength" && recipe.fade === "none" ? null : (
                        <Slider
                            key={key}
                            label={labels[key]}
                            accessibleLabel={`${label} ${labels[key].toLowerCase()}`}
                            range={ranges[key]}
                            value={adjustments?.[key] ?? recipe[key]}
                            onChange={(value) =>
                                change((old) =>
                                    adjust(old, element, {
                                        ...old.library[element].adjustments,
                                        [key]: value,
                                    }),
                                )
                            }
                        />
                    ),
                )}
                <InlineGroup>
                    <Button
                        size="xs"
                        disabled={!adjustments}
                        aria-label={`Reset to preset for ${name}`}
                        onClick={() =>
                            change((old) => adjust(old, element, {}))
                        }
                    >
                        Reset to preset
                    </Button>
                </InlineGroup>
            </Stack>
        </details>
    );
}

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
        const look = (element: Element) => {
            const { texture, edge, adjustments } = lab.library[element];
            return {
                texture: presetFor(lab, "texture", texture),
                edge: presetFor(lab, "edge", edge),
                adjustments,
            };
        };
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
            lead="Choose a texture for each part of the preview. Adjustments apply only to that part. Edit the preset itself on the Textures tab."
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
                                    applyAppCardTextures,
                                    "You applied the app textures to the card header and body.",
                                )
                            }
                        >
                            Use app card textures
                        </Button>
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
                            <Stack spacing="tight" key={element + kind}>
                                <PresetChoice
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
                                {kind === "texture" && (
                                    <TextureControls
                                        {...{ lab, change, element, label }}
                                    />
                                )}
                            </Stack>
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
                            {...library.page.adjustments}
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
