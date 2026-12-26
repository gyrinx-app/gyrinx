import { useMemo } from "react";
import {
    Button,
    Checkbox,
    InlineGroup,
    Stack,
    Text,
    type Member,
} from "../../ui";
import {
    every,
    PixelTexture,
    type EdgeStyle,
    type Side,
} from "../../pixel-texture";
import { Choice, Slider, title, useCopy } from "./controls";
import { edit, presetFor, type Lab } from "./lab";
import { GalleryCard, PresetChoice, PresetMaker } from "./presets";
import { AppElements, SeamSamples, small, useLook, type Look } from "./samples";
import {
    edgeSides,
    edgeStyles,
    ranges,
    toCode,
    type EdgeValue,
} from "./settings";
import type { ChangeLab } from "./TextureLab";

const labels = {
    edgeDepth: "Depth",
    edgeScale: "Spacing",
    shadow: "Shadow",
};

function EdgeThumb({ look, seed }: { look: Look; seed: string }) {
    const drawn = useLook(look)!;
    const recipe = useMemo(() => small(drawn.recipe), [drawn]);
    return (
        <span
            className="n26-texture-host n26-texture-sample n26-texture-thumb"
            data-shaped-sample
        >
            <PixelTexture contained seed={seed} recipe={recipe} />
        </span>
    );
}

export function EdgeTab({
    lab,
    change: changeLab,
    fighters,
}: {
    lab: Lab;
    change: ChangeLab;
    fighters: Member[];
}) {
    const { copy, message } = useCopy();
    const { seed } = lab;
    const { value } = lab.drafts.edge;
    const texture = presetFor(lab, "texture", lab.edgeOn);
    const surface = texture?.surface ?? "page";
    const change = (changes: Partial<EdgeValue>) =>
        changeLab((old) => edit(old, "edge", changes));
    const look = useMemo(() => ({ texture, edge: value }), [texture, value]);
    const { recipe } = useLook(look)!;
    const edge = edgeSides.every(
        (side) => value.edges[side] === value.edges.top,
    )
        ? value.edges.top
        : "mixed";

    return (
        <PresetMaker
            kind="edge"
            lab={lab}
            change={changeLab}
            gallery="grid grid-cols-2 gap-3 sm:grid-cols-4"
            thumb={(name, edge, card) => (
                <GalleryCard
                    key={name}
                    data-texture-surface={surface}
                    {...card}
                >
                    <EdgeThumb look={{ texture, edge }} seed={seed} />
                </GalleryCard>
            )}
            preview={
                <Stack>
                    <div className="p-2" data-texture-surface={surface}>
                        <div
                            className="n26-texture-host n26-texture-sample n26-texture-swatch"
                            data-shaped-sample
                            data-testid="edge"
                        >
                            <PixelTexture
                                contained
                                seed={seed}
                                recipe={recipe}
                            />
                        </div>
                    </div>
                    <Text variant="caption">
                        Drag the bottom right corner to resize it.
                    </Text>
                    <InlineGroup>
                        <Button
                            size="xs"
                            onClick={() =>
                                copy(toCode(value), "Recipe copied.")
                            }
                        >
                            Copy recipe
                        </Button>
                    </InlineGroup>
                    {message}
                </Stack>
            }
            controls={
                <>
                    <PresetChoice
                        id="edge-on"
                        label="Preview with texture"
                        kind="texture"
                        lab={lab}
                        value={lab.edgeOn}
                        onChange={(edgeOn) =>
                            changeLab((old) => ({ ...old, edgeOn }))
                        }
                    />
                    <Text variant="caption">
                        For the preview only. An edge preset does not keep a
                        texture.
                    </Text>
                    <Choice<EdgeStyle | "mixed">
                        id="texture-edges"
                        label="All sides"
                        value={edge}
                        options={
                            edge === "mixed"
                                ? ["mixed", ...edgeStyles]
                                : edgeStyles
                        }
                        onChange={(style) =>
                            style !== "mixed" && change({ edges: every(style) })
                        }
                    />
                    <div className="grid grid-cols-2 gap-2">
                        {edgeSides.map((side: Side) => (
                            <Choice
                                key={side}
                                id={`texture-edge-${side}`}
                                label={title(side)}
                                value={value.edges[side]}
                                options={edgeStyles}
                                onChange={(style) =>
                                    change({
                                        edges: {
                                            ...value.edges,
                                            [side]: style,
                                        },
                                    })
                                }
                            />
                        ))}
                    </div>
                    {(["edgeDepth", "edgeScale", "shadow"] as const).map(
                        (amount) => (
                            <Slider
                                key={amount}
                                label={labels[amount]}
                                range={ranges[amount]}
                                value={value[amount]}
                                onChange={(value) =>
                                    change({ [amount]: value })
                                }
                            />
                        ),
                    )}
                    <Text as="label" variant="small">
                        <Checkbox
                            checked={value.outline}
                            onChange={(event) =>
                                change({
                                    outline: event.target.checked,
                                })
                            }
                        />{" "}
                        Outline
                    </Text>
                </>
            }
        >
            <AppElements {...{ look, seed, fighters }} />
            <Text variant="caption">
                Where one element meets another, the upper or left one overlaps.
                If its side has no edge style, this uses Torn.
            </Text>
            <SeamSamples look={look} seed={seed} />
        </PresetMaker>
    );
}
