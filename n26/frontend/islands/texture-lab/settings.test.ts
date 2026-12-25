import { expect, it } from "vitest";
import { frames, recipes, type RecipeName } from "../../pixel-texture";
import {
    frameFromQuery,
    frameToQuery,
    fromQuery,
    labToQuery,
    start,
    startFrame,
    tabFromQuery,
    toCode,
    toQuery,
} from "./settings";

it.each(Object.keys(recipes) as RecipeName[])(
    "restores %s from its link",
    (name) => {
        const settings = start(name, "Wren & Nyx");
        settings.recipe = {
            ...settings.recipe,
            grain: 0.75,
            dither: "bayer8",
            edges: { top: "none", right: "torn", bottom: "cut", left: "none" },
        };
        expect(fromQuery(toQuery(settings))).toEqual(settings);
    },
);

it("ignores values the controls cannot produce", () => {
    expect(
        fromQuery("recipe=toString&pixel=0&grain=9&dither=x&edges=a.b.c.d"),
    ).toEqual(start("old-paper"));
});

it("copies only what differs from the plain recipe", () => {
    expect(JSON.parse(toCode(recipes.paper))).toEqual({
        ink: "sepia",
        mottle: 0.22,
        grain: 0.3,
        fibres: 0.45,
        scale: 34,
    });
});

it("restores made, invented and changed frames from their links", () => {
    const names = [
        ...Object.keys(frames),
        ...Array.from({ length: 40 }, (_, i) => `Wren & Nyx ${i}`),
    ];
    for (const name of names) {
        const settings = startFrame(name);
        expect(frameFromQuery(frameToQuery(settings))).toEqual(settings);
        settings.recipe = { ...settings.recipe, band: 21, metal: "brass" };
        expect(frameFromQuery(frameToQuery(settings))).toEqual(settings);
    }
});

it("restores the tab, texture and frame from one link", () => {
    const texture = start("rust", "Nyx");
    const frame = startFrame("Nyx 3");
    const link = labToQuery("frames", texture, frame);
    expect(tabFromQuery(link)).toBe("frames");
    expect(fromQuery(link)).toEqual(texture);
    expect(frameFromQuery(link)).toEqual(frame);
    expect(tabFromQuery("?tab=other")).toBe("textures");
});

it("ignores frame values the controls cannot produce", () => {
    expect(
        frameFromQuery("frame.band=900&frame.shape=star&frame.pixel=0"),
    ).toEqual(startFrame("hatch"));
});
