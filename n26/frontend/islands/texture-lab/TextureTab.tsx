import {
    useEffect,
    useMemo,
    useRef,
    useState,
    type CSSProperties,
} from "react";
import {
    Button,
    CardControlsContext,
    Checkbox,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
    type Member,
} from "../../ui";
import {
    every,
    generateTexture,
    PixelTexture,
    toSvg,
    type EdgeStyle,
    type Palette,
    type Recipe,
    type Side,
} from "../../pixel-texture";
import { CardSample } from "./CardSample";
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
    choices,
    edgeSides,
    edgeStyles,
    isShaped,
    ranges,
    recipeNames,
    seam,
    surfaces,
    toCode,
    type Amount,
    type Surface,
} from "./settings";
import {
    deleteTexture,
    openTexture,
    parts,
    savedTexture,
    saveTexture,
    textureChanged,
    textureFor,
    unsaved,
    type Lab,
    type Part,
} from "./lab";
import {
    PresetActions,
    showName,
    small,
    TextureCard,
    TextureChoice,
} from "./presets";
import type { ChangeLab } from "./TextureLab";

const labels: Record<Amount, string> = {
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
    edgeDepth: "Edge depth",
    edgeScale: "Edge spacing",
    shadow: "Shadow",
};
const groups: { title: string; amounts: Amount[] }[] = [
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
};
const partNames: Record<Part, string> = {
    header: "Card header",
    body: "Card body",
    button: "Buttons",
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
    const { from } = lab.texture;
    const { recipe, surface } = lab.texture.value;
    const shaped = isShaped(recipe);
    const changed = textureChanged(lab);
    const name = from === unsaved ? "new texture" : showName(from);
    const set = (value: Partial<Lab["texture"]["value"]>) =>
        changeLab((old) => ({
            ...old,
            texture: {
                ...old.texture,
                value: { ...old.texture.value, ...value },
            },
        }));
    const change = (changes: Partial<Recipe>) =>
        set({ recipe: { ...recipe, ...changes } });
    const open = (next: string) =>
        changeLab(
            (old) => openTexture(old, next),
            changed ? `You left ${name} without saving your changes.` : "",
        );
    const card = (option: string) => (
        <TextureCard
            key={option}
            name={option}
            value={savedTexture(lab, option)!}
            seed={seed}
            chosen={option === from}
            onChoose={() => option !== from && open(option)}
        />
    );
    const header = textureFor(lab, lab.parts.header);
    const body = textureFor(lab, lab.parts.body);
    const button = textureFor(lab, lab.parts.button)?.recipe;
    const buttonRecipe = useMemo(() => button && small(button), [button]);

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

    const down = useMemo(() => seam(recipe, "bottom"), [recipe]);
    const across = useMemo(() => seam(recipe, "right"), [recipe]);
    const edge = edgeSides.every(
        (side) => recipe.edges[side] === recipe.edges.top,
    )
        ? recipe.edges.top
        : "mixed";
    const seamStyle = {
        "--seam-depth": `${recipe.edgeDepth * recipe.pixel}px`,
    } as CSSProperties;

    return (
        <div data-texture-surface={surface}>
            <Stack spacing="page">
                <Section
                    heading="Choose a texture"
                    lead="Start from one of these, or make your own from scratch."
                >
                    <InlineGroup>
                        <Button onClick={() => open(unsaved)}>
                            New texture
                        </Button>
                    </InlineGroup>
                    {lab.textures.length > 0 && (
                        <>
                            <SectionHeading level={3} variant="card">
                                Your presets
                            </SectionHeading>
                            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                                {lab.textures.map(({ name }) => card(name))}
                            </div>
                            <SectionHeading level={3} variant="card">
                                Starting points
                            </SectionHeading>
                        </>
                    )}
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        {recipeNames.map(card)}
                    </div>
                </Section>

                <Editor
                    heading={`Edit ${name}`}
                    lead={
                        changed
                            ? "You have changes that are not saved. They show wherever this texture is used."
                            : "Changes show wherever this texture is used."
                    }
                    actions={
                        <PresetActions
                            kind="texture"
                            from={from}
                            presets={lab.textures}
                            changed={changed}
                            onSave={(name) =>
                                changeLab((old) => saveTexture(old, name))
                            }
                            onReset={() =>
                                changeLab(
                                    (old) => ({
                                        ...old,
                                        texture: {
                                            from,
                                            value:
                                                savedTexture(old, from) ??
                                                old.texture.value,
                                        },
                                    }),
                                    `You undid your changes to ${name}.`,
                                )
                            }
                            onDelete={() =>
                                changeLab(
                                    (old) => deleteTexture(old, from),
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
                                        ref={swatch}
                                        className="n26-texture-host n26-texture-sample n26-texture-swatch"
                                        data-shaped-sample={shaped || undefined}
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
                                Drag the bottom right corner to resize it.{" "}
                                {facts}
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
                                        side === "none"
                                            ? "Everywhere"
                                            : title(side)
                                    }
                                    onChange={(fade) => change({ fade })}
                                />
                                <Slider
                                    label={labels.fadeLength}
                                    range={ranges.fadeLength}
                                    value={recipe.fadeLength}
                                    onChange={(fadeLength) =>
                                        change({ fadeLength })
                                    }
                                />
                            </Stack>
                            <Stack as="section">
                                <SectionHeading level={3} variant="card">
                                    Edges
                                </SectionHeading>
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
                                        style !== "mixed" &&
                                        change({ edges: every(style) })
                                    }
                                />
                                <div className="grid grid-cols-2 gap-2">
                                    {edgeSides.map((side: Side) => (
                                        <Choice
                                            key={side}
                                            id={`texture-edge-${side}`}
                                            label={title(side)}
                                            value={recipe.edges[side]}
                                            options={edgeStyles}
                                            onChange={(style) =>
                                                change({
                                                    edges: {
                                                        ...recipe.edges,
                                                        [side]: style,
                                                    },
                                                })
                                            }
                                        />
                                    ))}
                                </div>
                                {(
                                    [
                                        "edgeDepth",
                                        "edgeScale",
                                        "shadow",
                                    ] as const
                                ).map((amount) => (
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
                                <Text as="label" variant="small">
                                    <Checkbox
                                        checked={recipe.outline}
                                        onChange={(event) =>
                                            change({
                                                outline: event.target.checked,
                                            })
                                        }
                                    />{" "}
                                    Outline
                                </Text>
                            </Stack>
                        </>
                    }
                >
                    <Section
                        heading="Fighter cards and buttons"
                        lead="Choose a texture for each part. The header stays black and the buttons keep their colour, as in the app."
                    >
                        <div className="grid gap-3 sm:grid-cols-3">
                            {parts.map((part) => (
                                <TextureChoice
                                    key={part}
                                    id={`texture-part-${part}`}
                                    label={partNames[part]}
                                    lab={lab}
                                    value={lab.parts[part]}
                                    onChange={(ref) =>
                                        changeLab((old) => ({
                                            ...old,
                                            parts: {
                                                ...old.parts,
                                                [part]: ref,
                                            },
                                        }))
                                    }
                                />
                            ))}
                        </div>
                        <InlineGroup variant="roomy">
                            {["Hire fighter", "Equip", "Start battle"].map(
                                (label) => (
                                    <Button
                                        key={label}
                                        variant="primary"
                                        className={
                                            buttonRecipe &&
                                            "n26-texture-host n26-texture-button"
                                        }
                                        data-shaped-sample={
                                            (buttonRecipe &&
                                                isShaped(buttonRecipe)) ||
                                            undefined
                                        }
                                    >
                                        {buttonRecipe && (
                                            <PixelTexture
                                                seed={seed + label}
                                                recipe={buttonRecipe}
                                            />
                                        )}
                                        {label}
                                    </Button>
                                ),
                            )}
                        </InlineGroup>
                        <div
                            className="n26-texture-members grid items-start gap-8 md:grid-cols-2 2xl:grid-cols-3"
                            onClickCapture={(event) => {
                                if ((event.target as Element).closest("a"))
                                    event.preventDefault();
                            }}
                        >
                            <CardControlsContext.Provider
                                value={{ csrfToken: "", frozen: false }}
                            >
                                {fighters.map((member) => (
                                    <CardSample
                                        key={member.card.name}
                                        {...{ member, header, body }}
                                    />
                                ))}
                            </CardControlsContext.Provider>
                        </div>
                        <Text variant="caption">
                            Each fighter’s name is its seed, so every card
                            differs and stays the same on each visit.
                        </Text>
                    </Section>

                    <Section
                        heading="Edges between elements"
                        lead="The upper or left panel overlaps its neighbour. If its edge style is None, this uses Torn."
                    >
                        <div className="grid gap-6 md:grid-cols-2">
                            <div
                                className="n26-texture-seam"
                                data-seam="below"
                                style={seamStyle}
                            >
                                <div
                                    className="n26-texture-host n26-texture-sample"
                                    data-shaped-sample
                                >
                                    <PixelTexture seed={seed} recipe={down} />
                                    <Text variant="small-emphasis">
                                        Gang roster
                                    </Text>
                                    <Text variant="small">
                                        Six fighters, 1,045¢
                                    </Text>
                                    <div className="h-10" />
                                </div>
                                <div className="n26-texture-sample">
                                    Stash and credits
                                </div>
                            </div>
                            <div
                                className="n26-texture-seam"
                                data-seam="beside"
                                style={seamStyle}
                            >
                                <div
                                    className="n26-texture-host n26-texture-sample min-h-36"
                                    data-shaped-sample
                                >
                                    <PixelTexture seed={seed} recipe={across} />
                                    Attacker
                                </div>
                                <div className="n26-texture-sample">
                                    Defender
                                </div>
                            </div>
                        </div>
                    </Section>
                </Editor>
            </Stack>
        </div>
    );
}
