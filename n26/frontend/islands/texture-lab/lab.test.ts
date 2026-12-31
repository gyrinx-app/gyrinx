import { expect, it } from "vitest";
import { every, plain, recipes } from "../../pixel-texture";
import {
    adjust,
    assign,
    edit,
    fromLink,
    isChanged,
    kinds,
    mergePresets,
    nameProblem,
    newLab,
    none,
    open,
    presetFor,
    remove,
    save,
    scratch,
    supplied,
    toLink,
    type Lab,
} from "./lab";
import { toCode } from "./settings";
import { starterLab } from "./starter";

const texture = (lab: Lab, changes: Partial<typeof plain>) =>
    edit(lab, "texture", {
        recipe: { ...lab.drafts.texture.value.recipe, ...changes },
    });
const own = save(texture(newLab, { chips: 0.6 }), "texture", "Sump grime");
const names = (lab: Lab, kind: "texture" | "edge" | "frame") =>
    lab.presets[kind].map(({ name }) => name);

it("restores a whole lab from its link", () => {
    let lab = texture(open(own, "texture", scratch), {
        grain: 0.35,
        contrast: 2.3,
        dither: "bayer8",
    });
    lab = edit(open(lab, "edge", "torn"), "edge", {
        edges: { ...every("burnt"), left: "none" },
        edgeDepth: 11,
        outline: true,
    });
    lab = save(lab, "edge", "Half burnt");
    lab = edit(open(lab, "frame", "Wren & Nyx 7"), "frame", {
        texture: "Sump grime",
    });
    lab = save(lab, "frame", "Zoë’s “cog” – 50%");
    lab = open(lab, "frame", "Wren & Nyx 9");
    lab = assign(lab, "header", "texture", "Sump grime");
    lab = assign(lab, "panel", "edge", "Half burnt");
    lab = assign(lab, "divider", "frame", "Zoë’s “cog” – 50%");
    lab = { ...lab, tab: "library", seed: "Ünder-hive & z", edgeOn: "rust" };

    const link = toLink(lab);
    expect(link).toMatch(/^[a-zA-Z0-9-]+$/);
    expect(fromLink(`https://example.com/lab?x=1#${link}`)).toEqual(lab);
});

it("shares adjustments independently for each use of a texture", () => {
    const original = assign(starterLab, "body", "texture", "Hazard 1 (Blue)");
    let lab = adjust(original, "header", { contrast: 2, strength: 0 });
    lab = adjust(lab, "body", { fadeLength: 0.45 });
    lab = assign(lab, "header", "edge", none);
    expect(lab.presets).toEqual(starterLab.presets);
    const link = toLink(lab);
    expect(link).toMatch(/^[a-zA-Z0-9-]+$/);
    expect(fromLink(link)).toEqual(lab);
    expect(lab.library.header.adjustments).toEqual({
        contrast: 2,
        strength: 0,
    });
    expect(lab.library.body.adjustments).toEqual({ fadeLength: 0.45 });
    expect(fromLink(link + "-zzz")!).toEqual(lab);
    expect(
        remove(lab, "texture", "Hazard 1 (Blue)").library.header.adjustments,
    ).toBeUndefined();
    expect(
        assign(lab, "body", "texture", "Louis").library.body.adjustments,
    ).toBeUndefined();
});

it("keeps a saved texture when its name becomes an app preset", () => {
    const name = "Gyrinx card header";
    const old = assign(save(newLab, "texture", name), "body", "texture", name);
    const restored = fromLink(toLink(old))!;
    expect(restored.library.body.texture).toBe("Gyrinx card header 2");
    expect(restored.drafts.texture.from).toBe(restored.library.body.texture);
    expect(restored.presets.texture[0].value).toEqual(old.drafts.texture.value);
});

it("restores every supplied preset without calling it changed", () => {
    for (const kind of kinds)
        for (const name of Object.keys(supplied[kind])) {
            const lab = open(newLab, kind, name);
            expect(fromLink(toLink(lab))).toEqual(lab);
            expect(isChanged(lab, kind)).toBe(false);
        }
});

it("ignores links and settings the lab cannot produce", () => {
    expect(fromLink("")).toBeUndefined();
    expect(fromLink("#costs-emea")).toBeUndefined();
    expect(fromLink("lab2-0-Wren")).toBeUndefined();
    const link = toLink(open(newLab, "texture", scratch)).split("-");
    // A library reference to nothing, then pixel size 0 and unknown settings.
    link[3] = `zz${link[3].slice(2)}`;
    link[6] = "0200l0zz00";
    const lab = fromLink(link.join("-"))!;
    expect(lab.library.page.texture).toBe(none);
    expect(lab.drafts.texture.value.recipe).toEqual(plain);
});

it("keeps changes out of the library until the preset is updated", () => {
    const used = assign(own, "body", "texture", "Sump grime");
    const changed = texture(used, { chips: 0.9 });
    expect(isChanged(changed, "texture")).toBe(true);
    const chips = (lab: Lab) =>
        presetFor(lab, "texture", lab.library.body.texture)!.recipe.chips;
    expect(chips(changed)).toBe(0.6);
    expect(chips(save(changed, "texture", "Sump grime"))).toBe(0.9);
});

it("clears a deleted texture from everything that used it", () => {
    let lab = assign(own, "body", "texture", "Sump grime");
    lab = save(
        edit(lab, "frame", { texture: "Sump grime" }),
        "frame",
        "Sump hatch",
    );
    lab = remove(lab, "texture", "Sump grime");
    expect(names(lab, "texture")).toEqual([]);
    expect(lab.library.body.texture).toBe(none);
    expect(lab.presets.frame[0].value.texture).toBe(none);
    expect(lab.drafts.texture.from).toBe("grime");
});

it("keeps both presets when a link reuses a name", () => {
    let other = save(texture(newLab, { chips: 0.9 }), "texture", "Sump grime");
    other = save(
        edit(other, "frame", { texture: "Sump grime" }),
        "frame",
        "Sump hatch",
    );
    const lab = mergePresets(own, other);
    expect(names(lab, "texture")).toEqual(["Sump grime", "Sump grime 2"]);
    expect(lab.presets.texture[0]).toEqual(own.presets.texture[0]);
    expect(lab.presets.frame[0].value.texture).toBe("Sump grime 2");
    expect(mergePresets(own, own)).toBe(own);
    // Opening the same link again adds nothing.
    expect(names(mergePresets(own, lab), "texture")).toHaveLength(2);

    const newest = mergePresets(own, other, true);
    expect(newest.presets.texture).toEqual(other.presets.texture);
});

it("refuses names already used by the same kind of preset", () => {
    expect(nameProblem(own, "texture", "sump GRIME ")).not.toBe("");
    expect(nameProblem(own, "texture", "Hazard stripes")).not.toBe("");
    expect(nameProblem(own, "edge", "None")).not.toBe("");
    expect(nameProblem(own, "edge", "Sump grime")).toBe("");
});

it("opens links from before edges were presets", () => {
    const frame = "f10b20630940965k70w901b0pf02";
    const lab = fromLink(
        `lab1-1-Wren-Sumpz20z26z20ash-tornz2dpaper-grime-Sumpz20z26z20ash-051y-Ashz20cog-${frame}-Sumpz20z26z20ash-2-Sumpz20z26z20ash-051y-Rags-151yo02p02q02r02-Ashz20cog-${frame}-Sumpz20z26z20ash`,
    )!;
    expect(lab.tab).toBe("frames");
    expect(names(lab, "texture")).toEqual(["Sump & ash", "Rags"]);
    expect(lab.presets.texture[1].value.recipe.edges).toEqual(every("none"));
    expect(names(lab, "edge")).toEqual(["Rags"]);
    expect(lab.presets.edge[0].value.edges).toEqual(every("torn"));
    expect(lab.presets.frame[0].value.texture).toBe("Sump & ash");
    expect(lab.library.header.texture).toBe("Sump & ash");
    expect(lab.library.body).toEqual({
        texture: "paper",
        edge: "torn",
        frame: none,
    });
    expect(lab.drafts.frame.from).toBe("Ash cog");
    for (const kind of kinds) expect(isChanged(lab, kind)).toBe(false);
    expect(fromLink(toLink(lab))).toEqual(lab);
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

it("starts from the presets in the link they were agreed in", () => {
    const link =
        "lab2-3-Wren-002s2s2v002t2s2v002v00002s00-2s-r2v-0-r2s-0-r2s-2s10620430h40h51e71o901a1eb0uc1yd01-4-1-1-Louis-001t11o30d52360u80k919d0fg19m03-Haz7aardz201z20z28Bluez29-030a50k70p80a90kb0ae2sf08m01-Haz7aardz201z20z28Randomz29-030a50k70p80a90kb0ae2sf08l04m01-Louisz202-003c11y30d51e60u80k90ud0fm03-Minorz20Burn-e203404508-Hatchz201-2s10620430h40h51e71o901a1eb0uc1yd01";
    const { presets, library, edgeOn } = fromLink(link)!;
    expect(starterLab).toMatchObject({ presets, library, edgeOn });
    expect(fromLink(toLink(starterLab))).toEqual(starterLab);
});
