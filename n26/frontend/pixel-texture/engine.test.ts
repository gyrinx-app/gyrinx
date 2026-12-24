import { describe, expect, it } from "vitest";
import { generateTexture, type Texture } from "./engine";
import { every, plain, recipes, type Recipe } from "./recipes";
import { toCssImage, toSvg } from "./svg";

const make = (recipe: Recipe, width = 160, height = 100, seed = "wren") =>
    generateTexture({ width, height, seed, recipe });

/** Expand path data back into cells, keyed by position. */
function cells({ paths }: Texture) {
    const found = new Map<string, string>();
    for (const [ink, path] of Object.entries(paths)) {
        if (ink === "sheet") continue;
        let x = 0,
            y = 0;
        for (const part of path.matchAll(
            /m(-?\d+) (-?\d+)h(\d+)v(\d+)h-\d+z/g,
        )) {
            const [dx, dy, width, height] = part.slice(1).map(Number);
            x += dx;
            y += dy;
            for (let row = 0; row < height; row++)
                for (let column = 0; column < width; column++) {
                    const key = `${x + column},${y + row}`;
                    expect(found.has(key)).toBe(false);
                    found.set(key, ink);
                }
        }
    }
    return found;
}

/** A short digest, so a changed pixel fails without printing whole paths. */
function digest(texture: Texture) {
    let hash = 0x811c9dc5;
    for (const letter of JSON.stringify(texture.paths))
        hash = Math.imul(hash ^ letter.charCodeAt(0), 0x01000193);
    return (hash >>> 0).toString(16);
}

describe("generateTexture", () => {
    it.each(Object.entries(recipes))("repeats %s for a seed", (_, recipe) => {
        expect(make(recipe)).toEqual(make(recipe));
        expect(make(recipe).paths).not.toEqual(
            make(recipe, 160, 100, "nyx").paths,
        );
        expect(cells(make(recipe)).size).toBeGreaterThan(0);
    });

    it("keeps published recipes unchanged for existing seeds", () => {
        const digests = Object.fromEntries(
            Object.entries(recipes).map(([name, recipe]) => [
                name,
                digest(make(recipe)),
            ]),
        );
        expect(digests).toMatchInlineSnapshot(`
          {
            "burnt-parchment": "f511b546",
            "damaged-plate": "6ca3a7c0",
            "grime": "679a84e5",
            "hazard-stripes": "718f2fa8",
            "old-paper": "4eef10db",
            "paper": "fbd291d9",
            "rust": "4981150e",
            "torn-paper": "1c816382",
          }
        `);
    });

    it("reveals more of the same texture as an element grows", () => {
        const recipe = { ...recipes["old-paper"], wear: 0 };
        const before = cells(make(recipe, 120, 80));
        const after = cells(make(recipe, 400, 300));
        for (let y = 0; y < 40; y++)
            for (let x = 0; x < 60; x++)
                expect(after.get(`${x},${y}`)).toBe(before.get(`${x},${y}`));
    });

    it("draws nothing for the plain recipe", () => {
        expect(make(plain).paths).toEqual({});
    });

    it("covers a cut element exactly and leaves no gap on uncut sides", () => {
        const cut = make({ ...plain, edges: every("cut") }, 100, 40);
        expect(cut.paths.sheet).toBe("m0 0h50v20h-50z");
        const torn = make(
            { ...plain, edges: { ...every("none"), bottom: "torn" } },
            100,
            40,
        );
        expect(torn.paths.sheet).toMatch(/^m0 0h50v/);
    });

    it("draws shadows only outside the element's shape", () => {
        const recipe = { ...plain, edges: every("cut"), shadow: 2 };
        const shadow = [...cells(make(recipe, 40, 40))].filter(
            ([, ink]) => ink === "shadow",
        );
        expect(shadow.length).toBeGreaterThan(0);
        for (const [key] of shadow) {
            const [x, y] = key.split(",").map(Number);
            expect(x >= 20 || y >= 20).toBe(true);
        }
    });

    it("copes with elements smaller than one texture pixel", () => {
        for (const recipe of Object.values(recipes))
            expect(make(recipe, 1, 1)).toMatchObject({ columns: 1, rows: 1 });
    });
});

describe("standalone output", () => {
    const texture = make(recipes.paper, 40, 20);
    it("writes only the inks it is given", () => {
        const svg = toSvg(texture, { shade: "#123456" });
        const file = new DOMParser().parseFromString(svg, "image/svg+xml");
        expect(file.querySelectorAll("path")).toHaveLength(1);
        expect(file.documentElement.getAttribute("width")).toBe("40");
    });
    it("escapes characters that would end a CSS image", () => {
        const image = toCssImage(texture, { shade: "#123456" });
        expect(image).toContain("fill='%23123456'");
        expect(image.slice(5, -2)).not.toMatch(/["#<>]/);
    });
});
