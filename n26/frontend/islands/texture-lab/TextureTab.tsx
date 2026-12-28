import { useEffect, useMemo, useRef, useState } from "react";
import {
    Button,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
    type Member,
} from "../../ui";
import {
    generateTexture,
    PixelTexture,
    toSvg,
    type Palette,
    type Recipe,
} from "../../pixel-texture";
import {
    Choice,
    ditherNames,
    Slider,
    title,
    useCopy,
    ZoomButtons,
} from "./controls";
import { edit, type Lab, type TextureValue } from "./lab";
import { GalleryCard, PresetMaker } from "./presets";
import { AppElements } from "./samples";
import {
    choices,
    ranges,
    surfaces,
    toCode,
    type Amount,
    type Surface,
} from "./settings";
import type { ChangeLab } from "./TextureLab";

type TextureAmount = Exclude<Amount, "edgeDepth" | "edgeScale" | "shadow">;
const labels: Record<TextureAmount, string> = {
    strength: "Strength",
    contrast: "Contrast",
    pixel: "Pixel size",
    scale: "Patch size",
    wash: "Wash",
    mottle: "Mottling",
    grain: "Grain",
    fibres: "Fibres",
    brushed: "Brushed metal",
    stains: "Stains",
    creases: "Creases",
    wear: "Worn sides",
    scratches: "Scratches",
    chips: "Chips",
    stripes: "Stripes",
    stripeWidth: "Stripe width",
    fadeLength: "Fade length",
};
const groups: { title: string; amounts: TextureAmount[] }[] = [
    { title: "Overall", amounts: ["strength", "contrast", "pixel", "scale"] },
    {
        title: "Surface",
        amounts: ["wash", "mottle", "grain", "fibres", "brushed"],
    },
    {
        title: "Damage",
        amounts: ["stains", "creases", "wear", "scratches", "chips"],
    },
    { title: "Stripes", amounts: ["stripes", "stripeWidth"] },
];
const surfaceNames: Record<Surface, string> = {
    page: "Page surface",
    paper: "Paper",
    steel: "Steel",
    accent: "Accent colour",
    header: "Black card header",
};

export function TextureTab({
    lab,
    change: changeLab,
    fighters,
}: {
    lab: Lab;
    change: ChangeLab;
    fighters: Member[];
}) {
    const [zoom, setZoom] = useState(1);
    const [facts, setFacts] = useState("");
    const { copy, message } = useCopy();
    const swatch = useRef<HTMLDivElement>(null);
    const { seed } = lab;
    const { value } = lab.drafts.texture;
    const { recipe, surface } = value;
    const set = (changes: Partial<TextureValue>) =>
        changeLab((old) => edit(old, "texture", changes));
    const change = (changes: Partial<Recipe>) =>
        set({ recipe: { ...recipe, ...changes } });
    const look = useMemo(() => ({ texture: value }), [value]);

    useEffect(() => {
        const element = swatch.current!;
        const measure = () => {
            const width = element.clientWidth,
                height = element.clientHeight;
            if (!width) return;
            const from = performance.now();
            const texture = generateTexture({ width, height, seed, recipe });
            const took = performance.now() - from;
            const size = Object.values(texture.paths).join("").length / 1024;
            setFacts(
                `${texture.columns} × ${texture.rows} pixels · ${size.toFixed(0)} KB of path data · generated in ${Math.max(1, Math.round(took))} ms`,
            );
        };
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        return () => observer.disconnect();
    }, [seed, recipe]);

    function copySvg() {
        const element = swatch.current!;
        const texture = generateTexture({
            width: element.clientWidth,
            height: element.clientHeight,
            seed,
            recipe,
        });
        // Read the live inks so the file matches the theme on screen.
        const palette: Palette = {};
        for (const path of element.querySelectorAll<SVGPathElement>(
            ".n26-texture path",
        ))
            palette[path.dataset.ink as keyof Palette] =
                getComputedStyle(path).fill;
        copy(toSvg(texture, palette), "SVG copied.");
    }

    return (
        <PresetMaker
            kind="texture"
            lab={lab}
            change={changeLab}
            gallery="grid grid-cols-2 gap-3 sm:grid-cols-4"
            thumb={(name, { surface, recipe }, card) => (
                <GalleryCard
                    key={name}
                    data-texture-surface={surface}
                    {...card}
                >
                    <span className="n26-texture-host n26-texture-sample n26-texture-thumb">
                        <PixelTexture seed={seed} recipe={recipe} />
                    </span>
                </GalleryCard>
            )}
            preview={
                <div data-texture-surface={surface}>
                    <Stack>
                        <div className="max-w-full overflow-x-auto p-2">
                            <div style={{ zoom }}>
                                <div
                                    ref={swatch}
                                    className="n26-texture-host n26-texture-sample n26-texture-swatch"
                                    data-testid="swatch"
                                >
                                    <PixelTexture
                                        contained
                                        seed={seed}
                                        recipe={recipe}
                                    />
                                </div>
                            </div>
                        </div>
                        <Text variant="caption">
                            Drag the bottom right corner to resize it. {facts}
                        </Text>
                        <InlineGroup>
                            <ZoomButtons zoom={zoom} setZoom={setZoom} />
                            <Button
                                size="xs"
                                onClick={() =>
                                    copy(toCode(recipe), "Recipe copied.")
                                }
                            >
                                Copy recipe
                            </Button>
                            <Button size="xs" onClick={copySvg}>
                                Copy SVG
                            </Button>
                        </InlineGroup>
                        {message}
                    </Stack>
                </div>
            }
            controls={
                <>
                    <Choice
                        id="texture-surface"
                        label="Surface"
                        value={surface}
                        options={surfaces}
                        name={(option) => surfaceNames[option]}
                        onChange={(value) => set({ surface: value })}
                    />
                    <Choice
                        id="texture-ink"
                        label="Ink"
                        value={recipe.ink}
                        options={choices.ink}
                        onChange={(ink) => change({ ink })}
                    />
                    <Choice
                        id="texture-dither"
                        label="Dither"
                        value={recipe.dither}
                        options={choices.dither}
                        name={(option) => ditherNames[option]}
                        onChange={(dither) => change({ dither })}
                    />
                    {groups.map((group) => (
                        <Stack as="section" key={group.title}>
                            <SectionHeading level={3} variant="card">
                                {group.title}
                            </SectionHeading>
                            {group.amounts.map((amount) => (
                                <Slider
                                    key={amount}
                                    label={labels[amount]}
                                    range={ranges[amount]}
                                    value={recipe[amount]}
                                    onChange={(value) =>
                                        change({ [amount]: value })
                                    }
                                />
                            ))}
                        </Stack>
                    ))}
                    <Stack as="section">
                        <SectionHeading level={3} variant="card">
                            Fade
                        </SectionHeading>
                        <Choice
                            id="texture-fade"
                            label="Strongest at"
                            value={recipe.fade}
                            options={choices.fade}
                            name={(side) =>
                                side === "none" ? "Everywhere" : title(side)
                            }
                            onChange={(fade) => change({ fade })}
                        />
                        <Slider
                            label={labels.fadeLength}
                            range={ranges.fadeLength}
                            value={recipe.fadeLength}
                            onChange={(fadeLength) => change({ fadeLength })}
                        />
                    </Stack>
                </>
            }
        >
            <AppElements {...{ look, seed, fighters }} />
        </PresetMaker>
    );
}
