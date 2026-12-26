import { expect, it } from "vitest";
import { every, plain, recipes } from "../../pixel-texture";
import {
    deleteTexture,
    frameChanged,
    fromLink,
    invent,
    mergePresets,
    nameProblem,
    newLab,
    none,
    openFrame,
    openTexture,
    saveFrame,
    saveTexture,
    textureChanged,
    textureFor,
    toLink,
    unsaved,
    type Lab,
} from "./lab";
import { frameNames, recipeNames, toCode } from "./settings";

const edit = (lab: Lab, changes: Partial<typeof plain>): Lab => ({
    ...lab,
    texture: {
        ...lab.texture,
        value: {
            ...lab.texture.value,
            recipe: { ...lab.texture.value.recipe, ...changes },
        },
    },
});
const own = saveTexture(edit(newLab, { chips: 0.6 }), "Sump grime");

it("restores a whole lab from its link", () => {
    let lab = edit(openTexture(own, unsaved), {
        grain: 0.35,
        contrast: 2.3,
        dither: "bayer8",
        edges: { ...every("torn"), left: "none" },
        outline: true,
    });
    lab = saveFrame(openFrame(lab, "Wren & Nyx 7"), "Zoë’s “cog” – 50%");
    lab = {
        ...lab,
        tab: "frames",
        seed: "Ünder-hive & z",
        parts: { header: "hazard-stripes", body: "Sump grime", button: "" },
    };
    const link = toLink(lab);
    expect(link).toMatch(/^[a-zA-Z0-9-]+$/);
    expect(fromLink(`https://example.com/lab?x=1#${link}`)).toEqual(lab);
});

it("restores every supplied texture and frame, and invented frames", () => {
    for (const name of recipeNames) {
        const lab = openTexture(newLab, name);
        expect(fromLink(toLink(lab))).toEqual(lab);
        expect(textureChanged(lab)).toBe(false);
    }
    const invented = Array.from({ length: 40 }, (_, i) => `Wren ${i}`);
    for (const name of [...frameNames, ...invented]) {
        const lab = openFrame(newLab, name);
        expect(fromLink(toLink(lab))).toEqual(lab);
        expect(frameChanged(lab)).toBe(false);
    }
    expect(invent("Wren 3")).toEqual(invent("Wren 3"));
});

it("ignores links and settings the lab cannot produce", () => {
    expect(fromLink("")).toBeUndefined();
    expect(fromLink("#costs-emea")).toBeUndefined();
    expect(fromLink("lab1-0-Wren")).toBeUndefined();
    const link = toLink(openTexture(newLab, unsaved)).split("-");
    // Pixel size 0, an unknown dither and an unknown setting.
    link[7] = "0200l0zz00";
    expect(fromLink(link.join("-"))!.texture.value.recipe).toEqual(plain);
});

it("shows unsaved changes wherever the texture is used, and keeps them on saving", () => {
    const changed = edit(newLab, { chips: 0.6 });
    expect(textureFor(changed, "grime")!.recipe.chips).toBe(0.6);
    expect(own.parts).toEqual({
        header: "hazard-stripes",
        body: "Sump grime",
        button: "Sump grime",
    });
    expect(own.frame.value.texture).toBe("Sump grime");
    expect(textureChanged(own)).toBe(false);
    expect(textureFor(own, "grime")!.recipe).toEqual(recipes.grime);
});

it("saves a frame with its texture and brings both back", () => {
    let lab = saveFrame(own, "Sump hatch");
    lab = {
        ...lab,
        frame: {
            ...lab.frame,
            value: { ...lab.frame.value, texture: "rust" },
        },
    };
    expect(frameChanged(lab)).toBe(true);
    expect(openFrame(lab, "Sump hatch").frame.value.texture).toBe("Sump grime");
});

it("clears a deleted texture from everything that used it", () => {
    const lab = deleteTexture(saveFrame(own, "Sump hatch"), "Sump grime");
    expect(lab.textures).toEqual([]);
    expect(lab.parts.body).toBe(none);
    expect(lab.frames[0].value.texture).toBe(none);
    expect(lab.texture.from).toBe("grime");
});

it("keeps both presets when a link reuses a name", () => {
    const other = saveFrame(
        saveTexture(edit(newLab, { chips: 0.9 }), "Sump grime"),
        "Sump hatch",
    );
    const lab = mergePresets(own, other);
    expect(lab.textures.map(({ name }) => name)).toEqual([
        "Sump grime",
        "Sump grime 2",
    ]);
    expect(lab.textures[0]).toEqual(own.textures[0]);
    expect(lab.frames[0].value.texture).toBe("Sump grime 2");
    expect(mergePresets(own, own)).toBe(own);
    // Opening the same link again adds nothing.
    expect(mergePresets(own, lab).textures).toHaveLength(2);

    const newest = mergePresets(own, other, true);
    expect(newest.textures).toEqual(other.textures);
});

it("refuses names that are already used", () => {
    expect(nameProblem(own.textures, "sump GRIME ")).not.toBe("");
    expect(nameProblem([], "Hazard stripes")).not.toBe("");
    expect(nameProblem([], "None")).not.toBe("");
    expect(nameProblem(own.textures, "Sump rust")).toBe("");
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
