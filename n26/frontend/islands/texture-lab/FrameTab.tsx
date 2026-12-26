import { useMemo, useState } from "react";
import {
    Button,
    Checkbox,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";
import { PixelFrame, type FrameRecipe } from "../../pixel-texture";
import { Choice, ditherNames, Slider, useCopy, ZoomButtons } from "./controls";
import { edit, invent, presetFor, type FrameValue, type Lab } from "./lab";
import { GalleryCard, PresetChoice, PresetMaker } from "./presets";
import {
    FigureSample,
    FramedDivider,
    FramedPanel,
    frameLook,
    StashText,
    type FrameLook,
} from "./samples";
import { frameChoices, frameRanges, type FrameAmount } from "./settings";
import type { ChangeLab } from "./TextureLab";

const groups: { heading: string; amounts: [FrameAmount, string][] }[] = [
    {
        heading: "Band",
        amounts: [
            ["pixel", "Pixel size"],
            ["band", "Width"],
            ["plateGap", "Plate length"],
            ["rings", "Inner rings"],
            ["shadow", "Shadow"],
        ],
    },
    {
        heading: "Blocks",
        amounts: [
            ["lugDepth", "Depth"],
            ["lugWidth", "Width"],
            ["lugGap", "Gap"],
            ["irregular", "Irregularity"],
        ],
    },
    {
        heading: "Rivets",
        amounts: [
            ["rivetSize", "Size"],
            ["rivetGap", "Gap"],
        ],
    },
    {
        heading: "Age",
        amounts: [
            ["mottle", "Mottling"],
            ["rust", "Rust"],
            ["damage", "Damage"],
        ],
    },
];

/** Halve the pixels, so a small sample keeps the proportions of a large one. */
const fine = <T extends { pixel: number }>(recipe: T): T => ({
    ...recipe,
    pixel: Math.max(1, Math.round(recipe.pixel / 2)),
});

function FrameThumb({
    look: { recipe, texture },
    seed,
}: {
    look: FrameLook;
    seed: string;
}) {
    const frame = useMemo(() => fine(recipe), [recipe]);
    const fill = useMemo(() => texture && fine(texture.recipe), [texture]);
    return (
        <span className="n26-texture-host block aspect-square">
            <PixelFrame seed={seed} recipe={frame} fill={fill} />
        </span>
    );
}

export function FrameTab({
    lab,
    change: changeLab,
}: {
    lab: Lab;
    change: ChangeLab;
}) {
    const [batch, setBatch] = useState(0);
    const [zoom, setZoom] = useState(1);
    const { copy, message } = useCopy();
    const { seed } = lab;
    const { value } = lab.drafts.frame;
    const { recipe: frame } = value;
    const texture = presetFor(lab, "texture", value.texture);
    const fill = texture?.recipe;
    const look = { recipe: frame, texture };
    const set = (changes: Partial<FrameValue>) =>
        changeLab((old) => edit(old, "frame", changes));
    const change = (changes: Partial<FrameRecipe>) =>
        set({ recipe: { ...frame, ...changes } });
    const invented = useMemo(
        () =>
            Array.from({ length: 8 }, (_, i) => {
                const name = `${seed} ${batch * 8 + i + 1}`;
                return { name, recipe: invent(name) };
            }),
        [seed, batch],
    );
    const thumb = (
        name: string,
        look: FrameLook,
        card: { label: string; chosen: boolean; onChoose: () => void },
    ) => (
        <GalleryCard
            key={name}
            data-texture-surface={look.texture?.surface ?? "page"}
            {...card}
        >
            <FrameThumb look={look} seed={seed} />
        </GalleryCard>
    );

    return (
        <PresetMaker
            kind="frame"
            lab={lab}
            change={changeLab}
            gallery="n26-frame-gallery"
            thumb={(name, value, card) =>
                thumb(name, frameLook(lab, value), card)
            }
            more={(choose, from) => (
                <>
                    <InlineGroup>
                        <SectionHeading level={3} variant="card">
                            Invented from the seed
                        </SectionHeading>
                        <Button size="xs" onClick={() => setBatch(batch + 1)}>
                            Invent more
                        </Button>
                    </InlineGroup>
                    <div className="n26-frame-gallery">
                        {invented.map(({ name, recipe }) =>
                            thumb(
                                name,
                                { recipe },
                                {
                                    label: name,
                                    chosen: name === from,
                                    onChoose: () => choose(name),
                                },
                            ),
                        )}
                    </div>
                </>
            )}
            preview={
                <div data-texture-surface={texture?.surface ?? "page"}>
                    <Stack>
                        <div className="max-w-full overflow-x-auto p-2">
                            <div style={{ zoom }}>
                                <div
                                    className="n26-texture-host n26-frame-sample"
                                    data-testid="frame"
                                >
                                    <PixelFrame
                                        seed={seed}
                                        recipe={frame}
                                        fill={fill}
                                    />
                                    {frame.shape !== "bar" && (
                                        <div className="text-center">
                                            <SectionHeading level={3}>
                                                95
                                            </SectionHeading>
                                            <Text variant="small-emphasis">
                                                Credits
                                            </Text>
                                        </div>
                                    )}
                                </div>
                            </div>
                        </div>
                        <Text variant="caption">
                            Drag the bottom right corner to resize it.
                        </Text>
                        <InlineGroup>
                            <ZoomButtons zoom={zoom} setZoom={setZoom} />
                            <Button
                                size="xs"
                                onClick={() =>
                                    copy(
                                        JSON.stringify(frame, null, 4),
                                        "Frame recipe copied.",
                                    )
                                }
                            >
                                Copy recipe
                            </Button>
                        </InlineGroup>
                        {message}
                    </Stack>
                </div>
            }
            controls={
                <>
                    <Stack as="section">
                        <SectionHeading level={3} variant="card">
                            Opening
                        </SectionHeading>
                        <Text as="label" variant="small" className="block">
                            <Checkbox
                                checked={frame.backing}
                                onChange={(event) =>
                                    change({
                                        backing: event.target.checked,
                                    })
                                }
                            />{" "}
                            Fill the opening
                        </Text>
                        <PresetChoice
                            id="frame-texture"
                            label="Texture"
                            kind="texture"
                            lab={lab}
                            value={value.texture}
                            disabled={!frame.backing}
                            onChange={(texture) => set({ texture })}
                        />
                    </Stack>
                    <Choice
                        id="frame-shape"
                        label="Shape"
                        value={frame.shape}
                        options={frameChoices.shape}
                        onChange={(shape) => change({ shape })}
                    />
                    <Choice
                        id="frame-metal"
                        label="Metal"
                        value={frame.metal}
                        options={frameChoices.metal}
                        onChange={(metal) => change({ metal })}
                    />
                    <Choice
                        id="frame-dither"
                        label="Dither"
                        value={frame.dither}
                        options={frameChoices.dither}
                        name={(option) => ditherNames[option]}
                        onChange={(dither) => change({ dither })}
                    />
                    <Choice
                        id="frame-side"
                        label="Blocks face"
                        value={frame.lugSide}
                        options={frameChoices.lugSide}
                        onChange={(lugSide) => change({ lugSide })}
                    />
                    <Text as="label" variant="small" className="block">
                        <Checkbox
                            checked={frame.outline}
                            onChange={(event) =>
                                change({
                                    outline: event.target.checked,
                                })
                            }
                        />{" "}
                        Outline
                    </Text>
                    {groups.map(({ heading, amounts }) => (
                        <Stack as="section" key={heading}>
                            <SectionHeading level={3} variant="card">
                                {heading}
                            </SectionHeading>
                            {amounts.map(([amount, label]) => (
                                <Slider
                                    key={amount}
                                    label={label}
                                    range={frameRanges[amount]}
                                    value={frame[amount]}
                                    onChange={(value) =>
                                        change({ [amount]: value })
                                    }
                                />
                            ))}
                        </Stack>
                    ))}
                </>
            }
        >
            <InlineGroup variant="roomy">
                <FigureSample look={look} seed={seed} />
            </InlineGroup>
            <FramedPanel look={look} seed={seed}>
                <StashText />
            </FramedPanel>
            <FramedDivider recipe={frame} seed={seed} />
        </PresetMaker>
    );
}
