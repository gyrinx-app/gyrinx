import {
    every,
    frames,
    inventFrame,
    plain,
    recipes,
    type EdgeStyle,
    type FrameName,
    type FrameRecipe,
    type Recipe,
    type RecipeName,
    type Side,
} from "../../pixel-texture";

export type Settings = {
    name: RecipeName;
    recipe: Recipe;
    seed: string;
    surface: string;
};

export const surfaces = ["page", "paper", "steel", "accent"];
const surfaceFor: Partial<Record<RecipeName, string>> = {
    "damaged-plate": "steel",
    rust: "steel",
    "hazard-stripes": "page",
    grime: "page",
};

export function start(name: RecipeName, seed = "Wren"): Settings {
    return {
        name,
        recipe: recipes[name],
        seed,
        surface: surfaceFor[name] ?? "paper",
    };
}

export const choices = {
    ink: ["neutral", "sepia", "rust"],
    dither: ["blue", "bayer2", "bayer4", "bayer8", "random"],
    fade: ["none", "top", "right", "bottom", "left"],
} as const;
export const edgeStyles: EdgeStyle[] = [
    "none",
    "cut",
    "torn",
    "burnt",
    "chipped",
    "stamp",
    "dissolve",
];
export const edgeSides: Side[] = ["top", "right", "bottom", "left"];

/** The limits of each slider, which also bound values read from a link. */
export const ranges = {
    strength: [0, 2, 0.05],
    contrast: [0.2, 3, 0.1],
    pixel: [1, 6, 1],
    scale: [4, 90, 1],
    wash: [0, 1, 0.05],
    mottle: [0, 1, 0.05],
    grain: [0, 1, 0.05],
    fibres: [0, 1, 0.05],
    brushed: [0, 1, 0.05],
    stains: [0, 1, 0.05],
    creases: [0, 1, 0.05],
    wear: [0, 1, 0.05],
    scratches: [0, 1, 0.05],
    chips: [0, 1, 0.05],
    stripes: [0, 1, 0.05],
    stripeWidth: [1, 20, 1],
    fadeLength: [0.05, 1, 0.05],
    edgeDepth: [1, 16, 1],
    edgeScale: [2, 40, 1],
    shadow: [0, 6, 1],
} satisfies Partial<Record<keyof Recipe, [number, number, number]>>;
export type Amount = keyof typeof ranges;

const includes = <T extends string>(
    list: readonly T[],
    value: string | null,
): value is T => list.includes(value as T);

/** Keep links short by writing only what differs from the named recipe. */
export function toQuery({ name, recipe, seed, surface }: Settings): string {
    const first = start(name, seed);
    const query = new URLSearchParams({ recipe: name, seed });
    if (surface !== first.surface) query.set("surface", surface);
    for (const key of Object.keys(plain) as (keyof Recipe)[]) {
        const value =
            key === "edges"
                ? edgeSides.map((side) => recipe.edges[side]).join(".")
                : String(recipe[key]);
        const base =
            key === "edges"
                ? edgeSides.map((side) => first.recipe.edges[side]).join(".")
                : String(first.recipe[key]);
        if (value !== base) query.set(key, value);
    }
    return query.toString();
}

/** Read a link, ignoring anything the controls could not have produced. */
export function fromQuery(search: string): Settings {
    const query = new URLSearchParams(search);
    const name = query.get("recipe");
    const settings = start(
        name && Object.hasOwn(recipes, name)
            ? (name as RecipeName)
            : "old-paper",
        query.get("seed") ?? undefined,
    );
    if (includes(surfaces, query.get("surface")))
        settings.surface = query.get("surface")!;
    const recipe = { ...settings.recipe };
    for (const key of Object.keys(ranges) as Amount[]) {
        const text = query.get(key);
        const value = Number(text);
        const [least, most] = ranges[key];
        if (text && value >= least && value <= most) recipe[key] = value;
    }
    const { ink, dither, fade } = Object.fromEntries(
        ["ink", "dither", "fade"].map((key) => [key, query.get(key)]),
    );
    if (includes(choices.ink, ink)) recipe.ink = ink;
    if (includes(choices.dither, dither)) recipe.dither = dither;
    if (includes(choices.fade, fade)) recipe.fade = fade;
    if (query.has("outline")) recipe.outline = query.get("outline") === "true";
    const edges = query.get("edges")?.split(".") ?? [];
    if (edges.length === 4 && edges.every((edge) => includes(edgeStyles, edge)))
        recipe.edges = Object.fromEntries(
            edgeSides.map((side, i) => [side, edges[i]]),
        ) as Recipe["edges"];
    return { ...settings, recipe };
}

/** The settings as code, holding only what differs from the plain recipe. */
export function toCode(recipe: Recipe): string {
    const changes = Object.fromEntries(
        Object.entries(recipe).filter(
            ([key, value]) =>
                JSON.stringify(value) !==
                JSON.stringify(plain[key as keyof Recipe]),
        ),
    );
    return JSON.stringify(changes, null, 4);
}

export const isShaped = (recipe: Recipe) =>
    edgeSides.some((side) => recipe.edges[side] !== "none");

/** Cut one side only, so the element can overlap its neighbour. */
export function seam(recipe: Recipe, side: Side): Recipe {
    const style = recipe.edges[side];
    return {
        ...recipe,
        edges: { ...every("none"), [side]: style === "none" ? "torn" : style },
        shadow: Math.max(2, recipe.shadow),
    };
}

export const frameChoices = {
    shape: ["ring", "hexagon", "box", "cut-box", "bar"],
    metal: ["iron", "steel", "brass"],
    dither: choices.dither,
    lugSide: ["outside", "inside", "both"],
} as const;

export const frameRanges = {
    pixel: [1, 6, 1],
    band: [2, 24, 1],
    lugDepth: [0, 14, 1],
    lugWidth: [2, 36, 1],
    lugGap: [2, 60, 1],
    irregular: [0, 1, 0.05],
    rivetSize: [0, 5, 0.2],
    rivetGap: [6, 60, 1],
    plateGap: [0, 120, 5],
    rings: [0, 4, 1],
    mottle: [0, 1, 0.05],
    rust: [0, 1, 0.05],
    damage: [0, 1, 0.05],
    shadow: [0, 8, 1],
} satisfies Partial<Record<keyof FrameRecipe, [number, number, number]>>;
export type FrameAmount = keyof typeof frameRanges;

export type FrameSettings = {
    /** A made frame's name, or the text an invented frame came from. */
    from: string;
    recipe: FrameRecipe;
};

export const startFrame = (from: string): FrameSettings => ({
    from,
    recipe: Object.hasOwn(frames, from)
        ? frames[from as FrameName]
        : inventFrame(from),
});

/** Frame settings share the address with the texture, under their own prefix. */
export function frameToQuery({ from, recipe }: FrameSettings): string {
    const first = startFrame(from).recipe;
    const query = new URLSearchParams({ "frame.from": from });
    for (const key of Object.keys(recipe) as (keyof FrameRecipe)[])
        if (recipe[key] !== first[key])
            query.set(`frame.${key}`, String(recipe[key]));
    return query.toString();
}

/** Read a frame from a link, ignoring anything the controls cannot produce. */
export function frameFromQuery(search: string): FrameSettings {
    const query = new URLSearchParams(search);
    const first = startFrame(query.get("frame.from") || "hatch");
    const recipe = { ...first.recipe };
    for (const key of Object.keys(frameRanges) as FrameAmount[]) {
        const text = query.get(`frame.${key}`);
        const [least, most] = frameRanges[key];
        const value = Number(text);
        if (text && value >= least && value <= most) recipe[key] = value;
    }
    const choose = <K extends keyof typeof frameChoices>(key: K) => {
        const value = query.get(`frame.${key}`);
        if (includes(frameChoices[key] as readonly string[], value))
            recipe[key] = value as FrameRecipe[K];
    };
    choose("shape");
    choose("metal");
    choose("dither");
    choose("lugSide");
    for (const key of ["outline", "backing"] as const) {
        const value = query.get(`frame.${key}`);
        if (value) recipe[key] = value === "true";
    }
    return { from: first.from, recipe };
}

export const frameNames = Object.keys(frames) as FrameName[];

export const tabs = ["textures", "frames"] as const;
export type Tab = (typeof tabs)[number];

/** The whole address of the lab, so a link reopens the same tab and settings. */
export const labToQuery = (
    tab: Tab,
    texture: Settings,
    frame: FrameSettings,
): string => `?tab=${tab}&${toQuery(texture)}&${frameToQuery(frame)}`;

export function tabFromQuery(search: string): Tab {
    const tab = new URLSearchParams(search).get("tab");
    return includes(tabs, tab) ? tab : "textures";
}
