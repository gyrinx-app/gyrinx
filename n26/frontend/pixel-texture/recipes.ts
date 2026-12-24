import type { Dither } from "./dither";

export type EdgeStyle =
    "none" | "cut" | "torn" | "burnt" | "chipped" | "stamp" | "dissolve";
/** Families of tone defined in pixel-texture.css, each with a dark variant. */
export type InkSet = "neutral" | "sepia" | "rust";
export type Side = "top" | "right" | "bottom" | "left";
export type Fade = "none" | Side;

/**
 * Everything that decides how a texture looks, apart from its seed, size and
 * colours. Amounts run from 0 to 1. Lengths are in texture pixels.
 */
export type Recipe = {
    /** Size of one texture pixel, in CSS pixels. */
    pixel: number;
    ink: InkSet;
    /** Opacity of the tones, where 1 is the ink set's own value. */
    contrast: number;
    dither: Dither;
    /** Multiplies every amount below. */
    strength: number;
    /** Width of the largest patches. */
    scale: number;
    wash: number;
    mottle: number;
    grain: number;
    fibres: number;
    brushed: number;
    stains: number;
    creases: number;
    scratches: number;
    chips: number;
    stripes: number;
    stripeWidth: number;
    /** Discolouration that gathers along the sides of the element. */
    wear: number;
    /** The side where the texture is strongest. */
    fade: Fade;
    /** How far a fade reaches across the element, from 0 to 1. */
    fadeLength: number;
    edges: Record<Side, EdgeStyle>;
    edgeDepth: number;
    edgeScale: number;
    shadow: number;
    outline: boolean;
};

export const plain: Recipe = {
    pixel: 2,
    ink: "neutral",
    contrast: 1,
    dither: "blue",
    strength: 1,
    scale: 28,
    wash: 0,
    mottle: 0,
    grain: 0,
    fibres: 0,
    brushed: 0,
    stains: 0,
    creases: 0,
    scratches: 0,
    chips: 0,
    stripes: 0,
    stripeWidth: 6,
    wear: 0,
    fade: "none",
    fadeLength: 1,
    edges: { top: "none", right: "none", bottom: "none", left: "none" },
    edgeDepth: 5,
    edgeScale: 9,
    shadow: 0,
    outline: false,
};

export const every = (style: EdgeStyle): Recipe["edges"] => ({
    top: style,
    right: style,
    bottom: style,
    left: style,
});

const recipe = (changes: Partial<Recipe>): Recipe => ({ ...plain, ...changes });

export const recipes = {
    paper: recipe({
        ink: "sepia",
        mottle: 0.22,
        grain: 0.3,
        fibres: 0.45,
        scale: 34,
    }),
    "old-paper": recipe({
        ink: "sepia",
        contrast: 0.8,
        mottle: 0.35,
        grain: 0.3,
        fibres: 0.25,
        stains: 0.4,
        creases: 0.5,
        wear: 0.55,
        scale: 40,
    }),
    "torn-paper": recipe({
        ink: "sepia",
        mottle: 0.25,
        grain: 0.3,
        fibres: 0.4,
        edges: every("torn"),
        shadow: 2,
    }),
    "burnt-parchment": recipe({
        ink: "sepia",
        mottle: 0.45,
        grain: 0.35,
        stains: 0.4,
        creases: 0.3,
        wear: 0.8,
        edges: every("burnt"),
        edgeDepth: 7,
        edgeScale: 14,
    }),
    grime: recipe({
        contrast: 1.6,
        mottle: 0.85,
        grain: 0.6,
        stains: 0.25,
        chips: 0.15,
        scale: 22,
        fade: "bottom",
        fadeLength: 0.9,
    }),
    "damaged-plate": recipe({
        brushed: 0.25,
        grain: 0.2,
        scratches: 0.6,
        chips: 0.5,
        wear: 0.25,
        dither: "bayer4",
        edges: every("chipped"),
        edgeDepth: 4,
        edgeScale: 7,
        outline: true,
    }),
    rust: recipe({
        ink: "rust",
        mottle: 0.25,
        stains: 1,
        wear: 0.7,
        chips: 0.4,
        grain: 0.4,
        scale: 18,
    }),
    "hazard-stripes": recipe({
        stripes: 1,
        contrast: 1.6,
        chips: 0.15,
        dither: "bayer4",
        fade: "top",
        fadeLength: 1,
    }),
} satisfies Record<string, Recipe>;

export type RecipeName = keyof typeof recipes;

/** How far a cut side reaches beyond the element, in CSS pixels. */
export const overhang = (recipe: Recipe, side: Side) =>
    recipe.edges[side] === "none" || recipe.edges[side] === "cut"
        ? 0
        : recipe.edgeDepth * recipe.pixel;
