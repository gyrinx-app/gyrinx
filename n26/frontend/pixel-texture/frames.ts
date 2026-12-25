import type { Dither } from "./dither";
import { hash, seedFrom } from "./noise";

export type FrameShape = "ring" | "hexagon" | "box" | "cut-box" | "bar";
/** Metals defined in pixel-texture.css. They look alike in both themes. */
export type Metal = "iron" | "steel" | "brass";
export type LugSide = "outside" | "inside" | "both";

/**
 * Everything that decides how a frame looks, apart from its seed and size.
 * Amounts run from 0 to 1. Lengths are in texture pixels.
 */
export type FrameRecipe = {
    /** Size of one texture pixel, in CSS pixels. */
    pixel: number;
    shape: FrameShape;
    metal: Metal;
    dither: Dither;
    band: number;
    /** Blocks along the edge. Equal width and gap make crenellations. */
    lugDepth: number;
    lugWidth: number;
    lugGap: number;
    lugSide: LugSide;
    rivetSize: number;
    rivetGap: number;
    /** Seams that divide the band into plates. Zero leaves it whole. */
    plateGap: number;
    /** Marks that follow the frame inside its opening. */
    rings: number;
    /** Moves, resizes and drops blocks so the frame looks handmade. */
    irregular: number;
    mottle: number;
    rust: number;
    damage: number;
    shadow: number;
    outline: boolean;
    /** Fill the opening with the surface colour. */
    backing: boolean;
};

export const plainFrame: FrameRecipe = {
    pixel: 2,
    shape: "ring",
    metal: "iron",
    dither: "blue",
    band: 9,
    lugDepth: 0,
    lugWidth: 14,
    lugGap: 24,
    lugSide: "outside",
    rivetSize: 0,
    rivetGap: 26,
    plateGap: 0,
    rings: 0,
    irregular: 0,
    mottle: 0.4,
    rust: 0,
    damage: 0,
    shadow: 3,
    outline: true,
    backing: true,
};

const frame = (changes: Partial<FrameRecipe>): FrameRecipe => ({
    ...plainFrame,
    ...changes,
});

export const frames = {
    hatch: frame({
        band: 8,
        lugDepth: 6,
        lugWidth: 15,
        lugGap: 26,
        rivetSize: 1.6,
        rivetGap: 30,
        irregular: 0.45,
        rust: 0.6,
        damage: 0.25,
    }),
    cog: frame({
        metal: "brass",
        band: 11,
        lugDepth: 6,
        lugWidth: 9,
        lugGap: 9,
        rivetSize: 2,
        rivetGap: 32,
        rings: 1,
        rust: 0.25,
    }),
    sigil: frame({
        metal: "steel",
        band: 4,
        lugDepth: 3,
        lugWidth: 5,
        lugGap: 40,
        lugSide: "both",
        rings: 3,
        irregular: 0.15,
        shadow: 2,
    }),
    nut: frame({
        shape: "hexagon",
        metal: "steel",
        band: 13,
        rivetSize: 2.6,
        rivetGap: 40,
        plateGap: 70,
        rust: 0.3,
        damage: 0.35,
    }),
    bulkhead: frame({
        shape: "cut-box",
        band: 8,
        lugDepth: 4,
        lugWidth: 18,
        lugGap: 34,
        rivetSize: 1.6,
        rivetGap: 16,
        plateGap: 60,
        irregular: 0.2,
        rust: 0.5,
        damage: 0.3,
    }),
    battlement: frame({
        shape: "box",
        metal: "steel",
        band: 5,
        lugDepth: 5,
        lugWidth: 8,
        lugGap: 8,
        damage: 0.5,
        mottle: 0.6,
    }),
    girder: frame({
        shape: "bar",
        band: 11,
        lugDepth: 5,
        lugWidth: 9,
        lugGap: 9,
        rivetSize: 1.8,
        rivetGap: 18,
        plateGap: 72,
        rust: 0.6,
        damage: 0.3,
    }),
} satisfies Record<string, FrameRecipe>;

export type FrameName = keyof typeof frames;

/** Make up a whole frame from a seed, keeping the shape if one is given. */
export function inventFrame(text: string, shape?: FrameShape): FrameRecipe {
    const seed = seedFrom(text) ^ 0x3c6ef372;
    let turn = 0;
    const roll = () => hash(turn++, 77, seed);
    const pick = <T>(options: readonly T[]) =>
        options[Math.floor(roll() * options.length)];
    const between = (least: number, most: number) =>
        Math.round(least + roll() * (most - least));
    const tenth = (most: number) => Math.round(roll() * most * 10) / 10;

    const chosen = pick([
        "ring",
        "ring",
        "ring",
        "hexagon",
        "cut-box",
    ] as const);
    const band = between(3, 12);
    const lugWidth = between(4, 18);
    const crenellated = roll() < 0.4;
    const heavy = band >= 6;
    return {
        ...plainFrame,
        shape: shape ?? chosen,
        metal: pick(["iron", "iron", "steel", "brass"] as const),
        dither: pick(["blue", "blue", "bayer4"] as const),
        band,
        lugDepth: roll() < 0.8 ? between(2, 7) : 0,
        lugWidth,
        lugGap: crenellated ? lugWidth : between(12, 44),
        lugSide: pick(["outside", "outside", "outside", "both"] as const),
        rivetSize: heavy && roll() < 0.75 ? between(10, 26) / 10 : 0,
        rivetGap: between(10, 36),
        plateGap: roll() < 0.4 ? between(30, 80) : 0,
        rings: roll() < 0.55 ? between(1, 3) : 0,
        irregular: crenellated ? 0 : tenth(0.6),
        mottle: 0.2 + tenth(0.6),
        rust: tenth(0.9),
        damage: tenth(0.6),
    };
}

/** Space the frame takes from each side of its element, in CSS pixels. */
export const frameInset = (recipe: FrameRecipe) =>
    (recipe.band +
        recipe.shadow +
        (recipe.lugSide === "inside" ? 1 : recipe.lugDepth) +
        (recipe.lugSide === "outside" ? 0 : recipe.lugDepth)) *
    recipe.pixel;
