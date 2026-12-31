import { createContext, useContext } from "react";
import { PixelTexture } from "./PixelTexture";
import { plain, type Recipe } from "./recipes";

/** Card header 2 from the texture lab. */
const hazard: Recipe = {
    ...plain,
    dither: "bayer8",
    contrast: 3,
    scale: 29,
    mottle: 0.05,
    brushed: 0.05,
    stripes: 1,
    stripeWidth: 8,
    fade: "top",
    fadeLength: 0.9,
};

// Omit grain too. Its bright flecks look like chips over dark surfaces.
const louis2: Recipe = {
    ...plain,
    strength: 1.2,
    scale: 13,
    mottle: 0.5,
    brushed: 0.2,
    stains: 0.3,
    fade: "bottom",
    fadeLength: 0.7,
};

const lightLouis2: Recipe = {
    ...louis2,
    strength: 0.7,
    contrast: 0.6,
};

export const fighterRecipes = {
    header: hazard,
    body: lightLouis2,
    menu: louis2,
};

/** A null seed leaves the card plain for comparisons and lab previews. */
export const FighterSeed = createContext<string | null>(null);

export function FighterTexture({
    part,
}: {
    part: keyof typeof fighterRecipes;
}) {
    const seed = useContext(FighterSeed);
    if (!seed) return null;
    return (
        <PixelTexture
            seed={part === "body" ? seed : seed + " " + part}
            recipe={fighterRecipes[part]}
        />
    );
}

export function FooterTexture() {
    return <PixelTexture seed="site-footer" recipe={fighterRecipes.body} />;
}
