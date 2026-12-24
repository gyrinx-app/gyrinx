import {
    useEffect,
    useLayoutEffect,
    useMemo,
    useRef,
    useState,
    type CSSProperties,
    type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import {
    Button,
    CardControlsContext,
    Checkbox,
    Field,
    InlineGroup,
    Input,
    NativeSelect,
    SectionHeading,
    SheetMember,
    Stack,
    StatusText,
    Text,
    type Member,
} from "../../ui";
import {
    every,
    generateTexture,
    PixelTexture,
    recipes,
    toSvg,
    type EdgeStyle,
    type Palette,
    type Recipe,
    type RecipeName,
    type Side,
} from "../../pixel-texture";
import {
    choices,
    edgeSides,
    edgeStyles,
    fromQuery,
    isShaped,
    ranges,
    seam,
    start,
    surfaces,
    toCode,
    toQuery,
    type Amount,
} from "./settings";

export type TextureLabProps = { fighters: Member[] };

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
const ditherNames = {
    blue: "Blue noise",
    bayer2: "Bayer 2 × 2",
    bayer4: "Bayer 4 × 4",
    bayer8: "Bayer 8 × 8",
    random: "Random",
};
const surfaceNames: Record<string, string> = {
    page: "Page surface",
    paper: "Paper",
    steel: "Steel",
    accent: "Accent colour",
};
/** Deep cuts would swallow an element this short. */
const small = (recipe: Recipe): Recipe => ({
    ...recipe,
    edgeDepth: Math.min(3, recipe.edgeDepth),
});
/** Large marks would strike through a single line of text. */
const underLabel = (recipe: Recipe): Recipe => ({
    ...small(recipe),
    creases: 0,
    scratches: recipe.scratches * 0.3,
    chips: recipe.chips * 0.3,
});
const thumbnails = Object.fromEntries(
    Object.entries(recipes).map(([name, recipe]) => [name, small(recipe)]),
) as Record<RecipeName, Recipe>;
const title = (text: string) =>
    text[0].toUpperCase() + text.slice(1).replaceAll("-", " ");

function Slider({
    name,
    value,
    onChange,
}: {
    name: Amount;
    value: number;
    onChange: (value: number) => void;
}) {
    const [least, most, step] = ranges[name];
    return (
        <Text as="label" variant="small" className="block">
            <span className="flex justify-between">
                {labels[name]}
                <span className="tabular-nums">{value}</span>
            </span>
            <Input
                className="accent-accent border-0! p-0! bg-transparent!"
                type="range"
                min={least}
                max={most}
                step={step}
                value={value}
                onChange={(event) => onChange(Number(event.target.value))}
            />
        </Text>
    );
}

function Choice<T extends string>({
    id,
    label,
    value,
    options,
    name = title,
    onChange,
}: {
    id: string;
    label: string;
    value: T;
    options: readonly T[];
    name?: (option: T) => string;
    onChange: (value: T) => void;
}) {
    return (
        <Field label={label} htmlFor={id}>
            <NativeSelect
                id={id}
                controlSize="sm"
                value={value}
                onChange={(event) => onChange(event.target.value as T)}
            >
                {options.map((option) => (
                    <option key={option} value={option}>
                        {name(option)}
                    </option>
                ))}
            </NativeSelect>
        </Field>
    );
}

function Section({
    heading,
    lead,
    children,
}: {
    heading: string;
    lead: string;
    children: ReactNode;
}) {
    return (
        <Stack as="section">
            <div>
                <SectionHeading level={2}>{heading}</SectionHeading>
                <Text variant="caption">{lead}</Text>
            </div>
            {children}
        </Stack>
    );
}

/** The live card, with the texture placed in its own header or behind it. */
function TexturedFighter({
    member,
    recipe,
    whole,
}: {
    member: Member;
    recipe: Recipe;
    whole: boolean;
}) {
    const holder = useRef<HTMLDivElement>(null);
    const [host, setHost] = useState<HTMLElement | null>(null);
    const shaped = isShaped(recipe);
    useLayoutEffect(() => {
        const element = holder.current!.querySelector<HTMLElement>(
            whole ? ".n26-model-card" : ".n26-model-header",
        );
        element?.classList.add("n26-texture-host");
        setHost(element);
        return () => element?.classList.remove("n26-texture-host");
    }, [whole]);
    useLayoutEffect(() => {
        host?.toggleAttribute("data-shaped-sample", shaped);
    }, [host, shaped]);
    return (
        <div ref={holder} data-whole-card={whole || undefined}>
            <SheetMember
                member={member}
                pending=""
                frozen={false}
                csrfToken=""
                openStatus={(event) => event.preventDefault()}
            />
            {host &&
                createPortal(
                    <PixelTexture seed={member.card.name} recipe={recipe} />,
                    host,
                )}
        </div>
    );
}

export function TextureLab({ fighters }: TextureLabProps) {
    const [settings, set] = useState(() => fromQuery(window.location.search));
    const [whole, setWhole] = useState(true);
    const [zoom, setZoom] = useState(1);
    const [message, notify] = useState("");
    const [facts, setFacts] = useState("");
    const swatch = useRef<HTMLDivElement>(null);
    const { recipe, seed, surface, name } = settings;
    const shaped = isShaped(recipe);
    const change = (changes: Partial<Recipe>) =>
        set((old) => ({ ...old, recipe: { ...old.recipe, ...changes } }));

    useEffect(() => {
        // Browsers limit how often a page may rewrite its address.
        const timer = setTimeout(
            () =>
                window.history.replaceState(
                    window.history.state,
                    "",
                    `?${toQuery(settings)}`,
                ),
            250,
        );
        return () => clearTimeout(timer);
    }, [settings]);

    useEffect(() => {
        const element = swatch.current!;
        const measure = () => {
            const width = element.clientWidth,
                height = element.clientHeight;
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

    async function copy(text: string, done: string) {
        try {
            await navigator.clipboard.writeText(text);
            notify(done);
        } catch {
            notify("Your browser blocked copying.");
        }
    }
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
    const button = useMemo(
        () => underLabel(shaped ? recipe : { ...recipe, edges: every("cut") }),
        [recipe, shaped],
    );
    const edge = edgeSides.every(
        (side) => recipe.edges[side] === recipe.edges.top,
    )
        ? recipe.edges.top
        : "mixed";
    const seamStyle = {
        "--seam-depth": `${recipe.edgeDepth * recipe.pixel}px`,
    } as CSSProperties;

    return (
        <div className="n26-texture-lab" data-texture-surface={surface}>
            <Stack spacing="page">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {(Object.keys(recipes) as RecipeName[]).map((option) => (
                        <Button
                            key={option}
                            variant="ghost"
                            aria-pressed={option === name}
                            className="block! h-auto! p-1! text-left! aria-pressed:outline-2 aria-pressed:outline-accent"
                            data-texture-surface={start(option).surface}
                            onClick={() => set(start(option, seed))}
                        >
                            <span
                                className="n26-texture-host n26-texture-sample n26-texture-thumb"
                                data-shaped-sample={
                                    isShaped(recipes[option]) || undefined
                                }
                            >
                                <PixelTexture
                                    contained
                                    seed={seed}
                                    recipe={thumbnails[option]}
                                />
                            </span>
                            <Text as="span" variant="caption">
                                {title(option)}
                            </Text>
                        </Button>
                    ))}
                </div>

                <Section
                    heading="Sample"
                    lead="Drag the bottom right corner to resize it. The texture extends instead of stretching or repeating."
                >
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
                    <Text variant="caption">{facts}</Text>
                    <InlineGroup>
                        {[0.75, 1, 1.25, 2, 4].map((level) => (
                            <Button
                                key={level}
                                size="xs"
                                variant={level === zoom ? "primary" : "ghost"}
                                aria-pressed={level === zoom}
                                onClick={() => setZoom(level)}
                            >
                                {level * 100}%
                            </Button>
                        ))}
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
                    <StatusText>{message}</StatusText>
                </Section>
            </Stack>

            <Stack spacing="generous">
                <Field
                    label="Seed"
                    htmlFor="texture-seed"
                    description="Use any text, such as a fighter ID."
                >
                    <Input
                        id="texture-seed"
                        value={seed}
                        onChange={(event) =>
                            set({ ...settings, seed: event.target.value })
                        }
                    />
                </Field>
                <InlineGroup>
                    <Button
                        size="xs"
                        onClick={() =>
                            set({
                                ...settings,
                                seed: Math.random().toString(36).slice(2, 10),
                            })
                        }
                    >
                        New seed
                    </Button>
                    <Button
                        size="xs"
                        variant="ghost"
                        onClick={() => set(start(name, seed))}
                    >
                        Reset recipe
                    </Button>
                </InlineGroup>
                <Choice
                    id="texture-surface"
                    label="Surface"
                    value={surface}
                    options={surfaces}
                    name={(option) => surfaceNames[option]}
                    onChange={(value) => set({ ...settings, surface: value })}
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
                                name={amount}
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
                        name="fadeLength"
                        value={recipe.fadeLength}
                        onChange={(fadeLength) => change({ fadeLength })}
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
                            style !== "mixed" && change({ edges: every(style) })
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
                    {(["edgeDepth", "edgeScale", "shadow"] as const).map(
                        (amount) => (
                            <Slider
                                key={amount}
                                name={amount}
                                value={recipe[amount]}
                                onChange={(value) =>
                                    change({ [amount]: value })
                                }
                            />
                        ),
                    )}
                    <Text as="label" variant="small">
                        <Checkbox
                            checked={recipe.outline}
                            onChange={(event) =>
                                change({ outline: event.target.checked })
                            }
                        />{" "}
                        Outline
                    </Text>
                </Stack>
            </Stack>

            <Stack spacing="page">
                <Section
                    heading="Fighter cards"
                    lead="Each fighter’s name is its seed, so every card differs and stays the same on each visit."
                >
                    <Text as="label" variant="small" className="block">
                        <Checkbox
                            checked={whole}
                            onChange={(event) => setWhole(event.target.checked)}
                        />{" "}
                        Texture the whole card
                    </Text>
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
                                <TexturedFighter
                                    key={member.card.name}
                                    {...{ member, recipe, whole }}
                                />
                            ))}
                        </CardControlsContext.Provider>
                    </div>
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
                            <div className="n26-texture-sample">Defender</div>
                        </div>
                    </div>
                </Section>

                <Section
                    heading="Buttons"
                    lead="The texture sits behind the label and follows the button’s colour."
                >
                    <InlineGroup variant="roomy">
                        {["Hire fighter", "Equip", "Start battle"].map(
                            (label) => (
                                <Button
                                    key={label}
                                    variant="primary"
                                    className="n26-texture-host n26-texture-button"
                                >
                                    <PixelTexture
                                        seed={seed + label}
                                        recipe={button}
                                    />
                                    {label}
                                </Button>
                            ),
                        )}
                    </InlineGroup>
                </Section>
            </Stack>
        </div>
    );
}
