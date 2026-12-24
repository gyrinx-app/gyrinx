import { useMemo, useState, type CSSProperties } from "react";
import {
    Button,
    Checkbox,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";
import {
    frameInset,
    frames,
    inventFrame,
    PixelFrame,
    type FrameRecipe,
    type Recipe,
} from "../../pixel-texture";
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
    frameToQuery,
    startFrame,
    type FrameAmount,
    type FrameSettings,
    type Settings,
} from "./settings";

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
const made = Object.fromEntries(
    frameNames.map((name) => [name, fine<FrameRecipe>(frames[name])]),
);

/** One frame in the gallery, drawn with the texture from the other tab. */
function Choose({
    label,
    chosen,
    onChoose,
    ...drawing
}: {
    label: string;
    chosen: boolean;
    onChoose: () => void;
    seed: string;
    recipe: FrameRecipe;
    fill?: Recipe;
}) {
    return (
        <Button
            variant="ghost"
            aria-pressed={chosen}
            className="block! h-auto! p-1! text-left! aria-pressed:outline-2 aria-pressed:outline-accent"
            onClick={onChoose}
        >
            <span className="n26-texture-host block aspect-square">
                <PixelFrame {...drawing} />
            </span>
            <Text as="span" variant="caption">
                {label}
            </Text>
        </Button>
    );
}

export function FrameTab({
    texture,
    settings,
    set,
    editTexture,
}: {
    /** The texture tab's settings, which fill the opening of every frame. */
    texture: Settings;
    settings: FrameSettings;
    set: (settings: FrameSettings) => void;
    editTexture: () => void;
}) {
    const [batch, setBatch] = useState(0);
    const [filled, setFilled] = useState(true);
    const [zoom, setZoom] = useState(1);
    const { copy, message } = useCopy();
    const { seed } = texture;
    const { from, recipe: frame } = settings;
    const changed = frameToQuery(settings) !== frameToQuery(startFrame(from));
    const change = (changes: Partial<FrameRecipe>) =>
        set({ from, recipe: { ...frame, ...changes } });
    const invented = useMemo(
        () =>
            Array.from({ length: 8 }, (_, i) => {
                const name = `${seed} ${batch * 8 + i + 1}`;
                return { name, recipe: fine(inventFrame(name)) };
            }),
        [seed, batch],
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
    const fill = filled ? texture.recipe : undefined;
    const smallFill = useMemo(
        () => (filled ? fine(texture.recipe) : undefined),
        [filled, texture.recipe],
    );
    const textureName = title(texture.name).toLowerCase();

    return (
        <Stack spacing="page">
            <Section
                heading="Choose a frame"
                lead={`Each opening shows your ${textureName} texture. Choosing a frame replaces your changes to the last one.`}
            >
                <div className="n26-frame-gallery">
                    {frameNames.map((option) => (
                        <Choose
                            key={option}
                            label={title(option)}
                            chosen={option === from}
                            onChoose={() => set(startFrame(option))}
                            {...{ seed, fill: smallFill, recipe: made[option] }}
                        />
                    ))}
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
                    {invented.map(({ name, recipe }) => (
                        <Choose
                            key={name}
                            label={name}
                            chosen={name === from}
                            onChoose={() => set(startFrame(name))}
                            {...{ seed, fill: smallFill, recipe }}
                        />
                    ))}
                </div>
            </Section>

            <Editor
                heading={`Edit ${Object.hasOwn(frames, from) ? from : `“${from}”`}`}
                lead={
                    changed
                        ? "You have changed this frame."
                        : "Change any setting to make it your own."
                }
                actions={
                    <Button
                        size="xs"
                        disabled={!changed}
                        onClick={() => set(startFrame(from))}
                    >
                        Reset frame
                    </Button>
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
                            <Text as="label" variant="small" className="block">
                                <Checkbox
                                    checked={filled && frame.backing}
                                    disabled={!frame.backing}
                                    onChange={(event) =>
                                        setFilled(event.target.checked)
                                    }
                                />{" "}
                                Add the {textureName} texture
                            </Text>
                            <InlineGroup>
                                <Button size="xs" onClick={editTexture}>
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
                                    change({ outline: event.target.checked })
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
                        <PixelFrame seed={seed} recipe={panel} fill={fill} />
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
    );
}
