import {
    every,
    frames,
    plain,
    plainFrame,
    type EdgeStyle,
    type FrameName,
    type FrameRecipe,
    type Recipe,
    type Side,
} from "../../pixel-texture";

export const surfaces = ["page", "paper", "steel", "accent", "header"] as const;
export type Surface = (typeof surfaces)[number];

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

/** The settings as code, holding only what differs from the plain recipe. */
export function toCode(recipe: Partial<Recipe>): string {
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

export const frameNames = Object.keys(frames) as FrameName[];

type Range = readonly [least: number, most: number, step: number];
type Field =
    | { key: string; range: Range }
    | { key: string; options: readonly (string | boolean)[] };

const numbers = (all: Record<string, readonly number[]>, keys: string[]) =>
    keys.map((key): Field => ({ key, range: all[key] as unknown as Range }));
const flag = (key: string): Field => ({ key, options: [false, true] });

/*
 * Links name each setting and choice by its position in these lists and in the
 * lists of choices above. Add new entries at the end, or old links change.
 */
const textureFields: Field[] = [
    ...numbers(ranges, [
        "strength",
        "contrast",
        "pixel",
        "scale",
        "wash",
        "mottle",
        "grain",
        "fibres",
        "brushed",
        "stains",
        "creases",
        "wear",
        "scratches",
        "chips",
        "stripes",
        "stripeWidth",
        "fadeLength",
        "edgeDepth",
        "edgeScale",
        "shadow",
    ]),
    { key: "ink", options: choices.ink },
    { key: "dither", options: choices.dither },
    { key: "fade", options: choices.fade },
    flag("outline"),
    ...edgeSides.map((key): Field => ({ key, options: edgeStyles })),
];
const frameFields: Field[] = [
    ...numbers(frameRanges, [
        "pixel",
        "band",
        "lugDepth",
        "lugWidth",
        "lugGap",
        "irregular",
        "rivetSize",
        "rivetGap",
        "plateGap",
        "rings",
        "mottle",
        "rust",
        "damage",
        "shadow",
    ]),
    { key: "shape", options: frameChoices.shape },
    { key: "metal", options: frameChoices.metal },
    { key: "dither", options: frameChoices.dither },
    { key: "lugSide", options: frameChoices.lugSide },
    flag("outline"),
    flag("backing"),
];

const edgeFields: Field[] = [
    ...edgeSides.map((key): Field => ({ key, options: edgeStyles })),
    ...numbers(ranges, ["edgeDepth", "edgeScale", "shadow"]),
    flag("outline"),
];

type Flat = Record<string, string | number | boolean>;

/** Write each setting that differs from `base` as three letters or digits. */
function pack(fields: Field[], value: Flat, base: Flat): string {
    return fields
        .map((field, i) => {
            const now = value[field.key];
            if (now === undefined) return "";
            const number =
                "range" in field
                    ? Math.round(Number(now) * (field.range[2] < 1 ? 100 : 1))
                    : field.options.indexOf(now as string);
            const same =
                field.key in base &&
                ("range" in field
                    ? Math.abs(Number(now) - Number(base[field.key])) < 0.005
                    : now === base[field.key]);
            return same
                ? ""
                : i.toString(36) + number.toString(36).padStart(2, "0");
        })
        .join("");
}

/** Read what `pack` wrote, ignoring anything the controls cannot produce. */
function unpack(fields: Field[], code: string, base: Flat): Flat {
    const value = { ...base };
    for (const [, index, digits] of code.matchAll(/(\w)(\w\w)/g)) {
        const field = fields[parseInt(index, 36)];
        const number = parseInt(digits, 36);
        if (!field) continue;
        if ("options" in field) {
            if (number in field.options)
                value[field.key] = field.options[number];
            continue;
        }
        const [least, most, step] = field.range;
        const amount = step < 1 ? number / 100 : number;
        if (amount >= least && amount <= most) value[field.key] = amount;
    }
    return value;
}

export const adjustmentKeys = ["strength", "contrast", "fadeLength"] as const;
export type Adjustments = Partial<
    Pick<Recipe, (typeof adjustmentKeys)[number]>
>;
const adjustmentFields = numbers(ranges, [...adjustmentKeys]);
export const packAdjustments = (values: Adjustments) =>
    pack(adjustmentFields, values, {});
export const unpackAdjustments = (part: string) =>
    unpack(adjustmentFields, part, {}) as Adjustments;

/** The part of a recipe that shapes the sides of an element. */
export type EdgeValue = Pick<
    Recipe,
    "edges" | "edgeDepth" | "edgeScale" | "shadow" | "outline"
>;
export const edgeOf = (recipe: Recipe): EdgeValue => ({
    edges: recipe.edges,
    edgeDepth: recipe.edgeDepth,
    edgeScale: recipe.edgeScale,
    shadow: recipe.shadow,
    outline: recipe.outline,
});
/** Give a texture an edge, or take its own edge away. */
export const withEdge = (recipe: Recipe, edge = edgeOf(plain)): Recipe => ({
    ...recipe,
    ...edge,
});

const flatten = ({ edges, ...rest }: Recipe): Flat => ({ ...rest, ...edges });
const plainTexture = flatten(plain);

export const packTexture = (recipe: Recipe) =>
    pack(textureFields, flatten(recipe), plainTexture);
export function unpackTexture(code: string): Recipe {
    const { top, right, bottom, left, ...rest } = unpack(
        textureFields,
        code,
        plainTexture,
    );
    return { ...rest, edges: { top, right, bottom, left } } as Recipe;
}
export const packEdge = (edge: EdgeValue) =>
    pack(edgeFields, flatten(withEdge(plain, edge)), plainTexture);
export function unpackEdge(code: string): EdgeValue {
    const { top, right, bottom, left, ...rest } = unpack(
        edgeFields,
        code,
        plainTexture,
    );
    return edgeOf({ ...rest, edges: { top, right, bottom, left } } as Recipe);
}
export const packFrame = (recipe: FrameRecipe) =>
    pack(frameFields, recipe, plainFrame);
export const unpackFrame = (code: string) =>
    unpack(frameFields, code, plainFrame) as FrameRecipe;
