import { createContext, useContext } from "react";
import { PixelTexture } from "./PixelTexture";
import { plain, type Recipe } from "./recipes";

/** Hazard 1 (Blue), without the fibres. */
const hazard: Recipe = {
    ...plain,
    scale: 10,
    mottle: 0.2,
    brushed: 0.1,
    stains: 0.2,
    stripes: 1,
    stripeWidth: 8,
    wear: 0.1,
    fade: "top",
    contrast: 3,
    fadeLength: 0.9,
};

const louis2: Recipe = {
    ...plain,
    strength: 1.2,
    scale: 13,
    mottle: 0.5,
    grain: 0.3,
    brushed: 0.2,
    stains: 0.3,
    chips: 0.15,
    fade: "bottom",
    fadeLength: 0.7,
};

const cardBody: Recipe = { ...louis2, strength: 0.7, contrast: 0.6, chips: 0 };

const surfaces = { header: hazard, body: cardBody, tabs: louis2, menu: louis2 };

/** A null seed leaves the card plain for comparisons and lab previews. */
export const FighterSeed = createContext<string | null>(null);

export function FighterTexture({ part }: { part: keyof typeof surfaces }) {
    const seed = useContext(FighterSeed);
    if (!seed) return null;
    return (
        <PixelTexture
            seed={part === "body" ? seed : seed + " " + part}
            recipe={surfaces[part]}
        />
    );
}

export function FooterTexture() {
    return <PixelTexture seed="site-footer" recipe={louis2} />;
}
