import { expect, it } from "vitest";
import { recipes, type RecipeName } from "../../pixel-texture";
import { fromQuery, start, toCode, toQuery } from "./settings";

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
