import { expect, it } from "vitest";
import {
    frames,
    inventFrame,
    recipes,
    type RecipeName,
} from "../../pixel-texture";
import {
    frameFromQuery,
    frameToQuery,
    fromQuery,
    start,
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

it("restores made and invented frames from their links", () => {
    const made = Object.values(frames);
    const invented = Array.from({ length: 40 }, (_, i) => inventFrame(`${i}`));
    for (const frame of [...made, ...invented])
        expect(frameFromQuery(frameToQuery(frame))).toEqual(frame);
});

it("ignores frame values the controls cannot produce", () => {
    expect(
        frameFromQuery("frame.band=900&frame.shape=star&frame.pixel=0"),
    ).toEqual(frames.hatch);
});
