import { useMemo, useState, type CSSProperties } from "react";
import {
    Button,
    Checkbox,
    InlineGroup,
    SectionHeading,
    StatusText,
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
import { Choice, ditherNames, Section, Slider, title } from "./controls";
import {
    frameChoices,
    frameNames,
    frameRanges,
    frameToQuery,
    type FrameAmount,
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

const same = (one: FrameRecipe, other: FrameRecipe) =>
    frameToQuery(one) === frameToQuery(other);

export function FrameLab({
    seed,
    fill,
    frame,
    setFrame,
}: {
    seed: string;
    fill: Recipe;
    frame: FrameRecipe;
    setFrame: (frame: FrameRecipe) => void;
}) {
    const [batch, setBatch] = useState(0);
    const [filled, setFilled] = useState(true);
    const [message, notify] = useState("");
    const change = (changes: Partial<FrameRecipe>) =>
        setFrame({ ...frame, ...changes });
    const invented = useMemo(
        () =>
            Array.from({ length: 8 }, (_, i) => {
                const name = `${seed} ${batch * 8 + i + 1}`;
                return { name, recipe: inventFrame(name) };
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
    const texture = filled ? fill : undefined;

    async function copy() {
        try {
            await navigator.clipboard.writeText(JSON.stringify(frame, null, 4));
            notify("Frame recipe copied.");
        } catch {
            notify("Your browser blocked copying.");
        }
    }

    return (
        <Section
            heading="Frames and motifs"
            lead="Rings, crenellations and rivets built from the same seed. The opening uses the texture above."
        >
            <div className="n26-frame-demo">
                <div
                    className="n26-texture-host n26-frame-sample"
                    data-frame-shape={frame.shape}
                    data-testid="frame"
                >
                    <PixelFrame seed={seed} recipe={frame} fill={texture} />
                    {frame.shape !== "bar" && (
                        <div className="text-center">
                            <SectionHeading level={3}>95</SectionHeading>
                            <Text variant="small-emphasis">Credits</Text>
                        </div>
                    )}
                </div>
                <div>
                    <div
                        className="n26-texture-host n26-frame-panel"
                        style={inset(panel)}
                    >
                        <PixelFrame seed={seed} recipe={panel} fill={texture} />
                        <Text variant="small-emphasis">Stash</Text>
                        <Text variant="small">
                            Boltgun, two frag grenades and 95¢
                        </Text>
                    </div>
                    <div
                        className="n26-texture-host mt-4"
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
                </div>
            </div>
            <InlineGroup>
                {frameNames.map((name) => (
                    <Button
                        key={name}
                        size="xs"
                        variant={
                            same(frame, frames[name]) ? "primary" : "default"
                        }
                        aria-pressed={same(frame, frames[name])}
                        onClick={() => setFrame(frames[name])}
                    >
                        {title(name)}
                    </Button>
                ))}
                <Button size="xs" variant="ghost" onClick={copy}>
                    Copy frame recipe
                </Button>
            </InlineGroup>
            <StatusText>{message}</StatusText>

            <div>
                <SectionHeading level={3} variant="card">
                    Invented from the seed
                </SectionHeading>
                <Text variant="caption">
                    Choose one to edit it. Each comes from the seed and its
                    number.
                </Text>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {invented.map(({ name, recipe }) => (
                    <Button
                        key={name}
                        variant="ghost"
                        className="block! h-auto! p-1!"
                        aria-label={`Use frame ${name}`}
                        onClick={() => setFrame(recipe)}
                    >
                        <span className="n26-texture-host block aspect-square">
                            <PixelFrame seed={seed} recipe={recipe} />
                        </span>
                    </Button>
                ))}
            </div>
            <InlineGroup>
                <Button size="xs" onClick={() => setBatch(batch + 1)}>
                    Invent more
                </Button>
            </InlineGroup>

            <div className="grid gap-6 sm:grid-cols-2">
                <div className="grid grid-cols-2 items-end gap-2">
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
                    <Text as="label" variant="small">
                        <Checkbox
                            checked={frame.outline}
                            onChange={(event) =>
                                change({ outline: event.target.checked })
                            }
                        />{" "}
                        Outline
                    </Text>
                    <Text as="label" variant="small">
                        <Checkbox
                            checked={filled}
                            onChange={(event) =>
                                setFilled(event.target.checked)
                            }
                        />{" "}
                        Texture the opening
                    </Text>
                </div>
                {groups.map(({ heading, amounts }) => (
                    <div key={heading}>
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
                    </div>
                ))}
            </div>
        </Section>
    );
}
