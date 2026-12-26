import { every, frames, plain, type Recipe } from "../../pixel-texture";
import { newLab, type Lab, type TextureValue } from "./lab";
import { edgeOf } from "./settings";

const none = "none";
const texture = (changes: Partial<Recipe>): TextureValue => ({
    surface: "page",
    recipe: { ...plain, ...changes },
});
const hazard: Partial<Recipe> = {
    scale: 10,
    mottle: 0.2,
    fibres: 0.25,
    brushed: 0.1,
    stains: 0.2,
    stripes: 1,
    stripeWidth: 8,
    wear: 0.1,
    fade: "top",
};
const louis = texture({
    contrast: 0.6,
    strength: 0.65,
    scale: 13,
    mottle: 0.75,
    grain: 0.3,
    brushed: 0.2,
    stains: 0.45,
    chips: 0.15,
    fade: "bottom",
    fadeLength: 0.45,
});
const minorBurn = edgeOf({
    ...plain,
    edges: { ...every("none"), bottom: "burnt" },
    edgeDepth: 4,
    edgeScale: 8,
});
const hatch = {
    texture: "Louis",
    recipe: {
        ...frames.hatch,
        band: 6,
        lugDepth: 4,
        lugWidth: 17,
        lugGap: 17,
        rivetSize: 0,
        rivetGap: 60,
        rings: 1,
        irregular: 0.5,
        mottle: 0.5,
        rust: 0.3,
        damage: 0.7,
        shadow: 1,
    },
};
const wear = (texture: string, edge = none) => ({ texture, edge, frame: none });

/**
 * What the lab opens with when there is no link and nothing saved: the grime
 * and hazard presets agreed so far, each of which can be changed or deleted.
 */
export const starterLab: Lab = {
    ...newLab,
    tab: "library",
    presets: {
        texture: [
            { name: "Louis", value: louis },
            { name: "Hazard 1 (Blue)", value: texture(hazard) },
            {
                name: "Hazard 1 (Random)",
                value: texture({ ...hazard, dither: "random" }),
            },
            {
                name: "Louis 2",
                value: texture({
                    ...louis.recipe,
                    contrast: 0.7,
                    strength: 1.2,
                    mottle: 0.5,
                    stains: 0.3,
                    fadeLength: 1,
                }),
            },
        ],
        edge: [{ name: "Minor Burn", value: minorBurn }],
        frame: [{ name: "Hatch 1", value: hatch }],
    },
    drafts: {
        texture: { from: "Louis", value: louis },
        edge: { from: "Minor Burn", value: minorBurn },
        frame: { from: "Hatch 1", value: hatch },
    },
    library: {
        ...newLab.library,
        primary: wear("Louis", "Minor Burn"),
        secondary: wear("Louis 2"),
        header: wear("Hazard 1 (Blue)", "Minor Burn"),
        body: wear("Louis 2"),
        panel: wear("Louis 2"),
        figure: { texture: none, edge: none, frame: "Hatch 1" },
    },
    edgeOn: "Louis",
};
