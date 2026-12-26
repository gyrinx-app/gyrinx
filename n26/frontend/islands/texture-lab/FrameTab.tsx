import { useMemo, useState, type CSSProperties } from "react";
import {
    Button,
    Checkbox,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";
import { frameInset, PixelFrame, type FrameRecipe } from "../../pixel-texture";
import {
    Choice,
    ditherNames,
    Editor,
    Section,
    Slider,
    title,
    useCopy,
    ZoomButtons,
} from "./controls";
import {
    frameChoices,
    frameNames,
    frameRanges,
    type FrameAmount,
} from "./settings";
import {
    deleteFrame,
    frameChanged,
    invent,
    openFrame,
    openTexture,
    savedFrame,
    saveFrame,
    textureChanged,
    textureFor,
    unsaved,
    type FrameValue,
    type Lab,
    type TextureValue,
} from "./lab";
import { cardClass, PresetActions, showName, TextureChoice } from "./presets";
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

const inset = (recipe: FrameRecipe) =>
    ({ "--frame-inset": `${frameInset(recipe)}px` }) as CSSProperties;

/** Halve the pixels, so a small sample keeps the proportions of a large one. */
const fine = <T extends { pixel: number }>(recipe: T): T => ({
    ...recipe,
    pixel: Math.max(1, Math.round(recipe.pixel / 2)),
});

/** One frame in the gallery, with its texture in the opening. */
function FrameCard({
    name,
    recipe,
    texture,
    seed,
    chosen,
    onChoose,
}: {
    name: string;
    recipe: FrameRecipe;
    texture?: TextureValue;
    seed: string;
    chosen: boolean;
    onChoose: () => void;
}) {
    const frame = useMemo(() => fine(recipe), [recipe]);
    const fill = useMemo(() => texture && fine(texture.recipe), [texture]);
    return (
        <Button
            variant="ghost"
            aria-pressed={chosen}
            className={cardClass}
            data-texture-surface={texture?.surface ?? "page"}
            onClick={onChoose}
        >
            <span className="n26-texture-host block aspect-square">
                <PixelFrame seed={seed} recipe={frame} fill={fill} />
            </span>
            <Text as="span" variant="caption">
                {showName(name)}
            </Text>
        </Button>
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
    const { from } = lab.frame;
    const { recipe: frame, texture: ref } = lab.frame.value;
    const texture = textureFor(lab, ref);
    const fill = texture?.recipe;
    const changed = frameChanged(lab);
    const name = from === unsaved ? "new frame" : showName(from);
    const set = (value: Partial<FrameValue>) =>
        changeLab((old) => ({
            ...old,
            frame: { from, value: { ...old.frame.value, ...value } },
        }));
    const change = (changes: Partial<FrameRecipe>) =>
        set({ recipe: { ...frame, ...changes } });
    const open = (next: string) =>
        changeLab(
            (old) => openFrame(old, next),
            changed ? `You left ${name} without saving your changes.` : "",
        );
    function editTexture() {
        const leaving = ref !== lab.texture.from && textureChanged(lab);
        changeLab(
            (old) => ({
                ...(ref === old.texture.from ? old : openTexture(old, ref)),
                tab: "textures",
            }),
            leaving
                ? `You left ${showName(lab.texture.from) || "new texture"} without saving your changes.`
                : "",
        );
    }
    const invented = useMemo(
        () =>
            Array.from({ length: 8 }, (_, i) => {
                const name = `${seed} ${batch * 8 + i + 1}`;
                return { name, recipe: invent(name) };
            }),
        [seed, batch],
    );
    const card = (name: string, value: FrameValue) => (
        <FrameCard
            key={name}
            name={name}
            recipe={value.recipe}
            texture={textureFor(lab, value.texture)}
            seed={seed}
            chosen={name === from}
            onChoose={() => name !== from && open(name)}
        />
    );
    const panel = useMemo<FrameRecipe>(
        () => ({
            ...frame,
            shape: frame.shape === "box" ? "box" : "cut-box",
            rings: 0,
        }),
        [frame],
    );
    const bar = useMemo<FrameRecipe>(
        () => ({ ...frame, shape: "bar" }),
        [frame],
    );

    return (
        <div data-texture-surface={texture?.surface ?? "page"}>
            <Stack spacing="page">
                <Section
                    heading="Choose a frame"
                    lead="Start from one of these, or make your own from scratch. Your presets keep their own texture. The others show the texture you are using."
                >
                    <InlineGroup>
                        <Button onClick={() => open(unsaved)}>New frame</Button>
                    </InlineGroup>
                    {lab.frames.length > 0 && (
                        <>
                            <SectionHeading level={3} variant="card">
                                Your presets
                            </SectionHeading>
                            <div className="n26-frame-gallery">
                                {lab.frames.map(({ name, value }) =>
                                    card(name, value),
                                )}
                            </div>
                            <SectionHeading level={3} variant="card">
                                Starting points
                            </SectionHeading>
                        </>
                    )}
                    <div className="n26-frame-gallery">
                        {frameNames.map((name) =>
                            card(name, savedFrame(lab, name)),
                        )}
                    </div>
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
                            card(name, { recipe, texture: ref }),
                        )}
                    </div>
                </Section>

                <Editor
                    heading={`Edit ${name}`}
                    lead={
                        changed
                            ? "You have changes that are not saved."
                            : "Saving a preset keeps the frame and its texture together."
                    }
                    actions={
                        <PresetActions
                            kind="frame"
                            from={from}
                            presets={lab.frames}
                            changed={changed}
                            onSave={(name) =>
                                changeLab((old) => saveFrame(old, name))
                            }
                            onReset={() =>
                                changeLab(
                                    (old) => openFrame(old, from),
                                    `You undid your changes to ${name}.`,
                                )
                            }
                            onDelete={() =>
                                changeLab(
                                    (old) => deleteFrame(old, from),
                                    `You deleted ${name}.`,
                                )
                            }
                        />
                    }
                    preview={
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
                    }
                    controls={
                        <>
                            <Stack as="section">
                                <SectionHeading level={3} variant="card">
                                    Opening
                                </SectionHeading>
                                <Text
                                    as="label"
                                    variant="small"
                                    className="block"
                                >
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
                                <TextureChoice
                                    id="frame-texture"
                                    label="Texture"
                                    lab={lab}
                                    value={ref}
                                    onChange={(texture) => set({ texture })}
                                />
                                <InlineGroup>
                                    <Button
                                        size="xs"
                                        disabled={!texture}
                                        onClick={editTexture}
                                    >
                                        Edit texture
                                    </Button>
                                </InlineGroup>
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
                    <Section
                        heading="On other elements"
                        lead="The same settings around a panel and as a divider."
                    >
                        <div
                            className="n26-texture-host n26-frame-panel"
                            style={inset(panel)}
                            data-testid="frame-panel"
                        >
                            <PixelFrame
                                seed={seed}
                                recipe={panel}
                                fill={fill}
                            />
                            <Text variant="small-emphasis">Stash</Text>
                            <Text variant="small">
                                Boltgun, two frag grenades and 95¢
                            </Text>
                        </div>
                        <div
                            className="n26-texture-host"
                            style={{
                                height:
                                    (frame.band +
                                        2 * (frame.lugDepth + frame.shadow) +
                                        2) *
                                    frame.pixel,
                            }}
                        >
                            <PixelFrame seed={seed} recipe={bar} />
                        </div>
                    </Section>
                </Editor>
            </Stack>
        </div>
    );
}
