import { describe, expect, it } from "vitest";
import { generateFrame } from "./frame-engine";
import { frames, inventFrame, plainFrame, type FrameRecipe } from "./frames";

const make = (recipe: FrameRecipe, seed = "wren", width = 200, height = 200) =>
    generateFrame({ width, height, seed, recipe });

/** Draw one ink's path data as a set of cells. */
function cells(path = "") {
    const found = new Set<string>();
    let x = 0,
        y = 0;
    for (const part of path.matchAll(/m(-?\d+) (-?\d+)h(\d+)v(\d+)/g)) {
        const [dx, dy, width, height] = part.slice(1).map(Number);
        x += dx;
        y += dy;
        for (let row = 0; row < height; row++)
            for (let column = 0; column < width; column++)
                found.add(`${x + column},${y + row}`);
    }
    return found;
}

function digest(value: unknown) {
    let hash = 0x811c9dc5;
    for (const letter of JSON.stringify(value))
        hash = Math.imul(hash ^ letter.charCodeAt(0), 0x01000193);
    return (hash >>> 0).toString(16);
}

describe("generateFrame", () => {
    it("keeps published frames unchanged for existing seeds", () => {
        const digests = Object.fromEntries(
            Object.entries(frames).map(([name, recipe]) => [
                name,
                digest(make(recipe).paths),
            ]),
        );
        expect(digests).toMatchInlineSnapshot(`
          {
            "battlement": "ac2d2d10",
            "bulkhead": "c1e976fc",
            "cog": "fb241f0b",
            "girder": "1311061d",
            "hatch": "3b413f44",
            "nut": "fe94e107",
            "sigil": "c40c3e1c",
          }
        `);
    });

    it.each(Object.entries(frames))("varies %s with the seed", (_, recipe) => {
        expect(make(recipe).paths).not.toEqual(make(recipe, "nyx").paths);
    });

    it("draws a true ring, symmetrical before any noise", () => {
        const metal = cells(make(plainFrame).paths.sheet);
        expect(metal.size).toBeGreaterThan(0);
        for (const cell of metal) {
            const [x, y] = cell.split(",").map(Number);
            expect(metal.has(`${99 - x},${y}`)).toBe(true);
            expect(metal.has(`${y},${x}`)).toBe(true);
        }
    });

    it("never clips metal at the element's own edge", () => {
        for (let i = 0; i < 30; i++)
            for (const cell of cells(make(inventFrame(`${i}`)).paths.sheet)) {
                const [x, y] = cell.split(",").map(Number);
                expect(Math.min(x, y, 99 - x, 99 - y)).toBeGreaterThan(0);
            }
    });

    it("adds blocks and rivets only where asked", () => {
        const plain = cells(make(plainFrame).paths.sheet);
        // The outline moves in to make room, so compare counts.
        const blocks = cells(
            make({ ...plainFrame, lugDepth: 6, band: 9 }).paths.sheet,
        );
        expect(blocks).not.toEqual(plain);
        expect(make(plainFrame).paths.fibre).toBeUndefined();
        expect(make({ ...plainFrame, rivetSize: 2 }).paths.fibre).toBeDefined();
    });

    it("runs a bar from one side of the element to the other", () => {
        const { paths } = make(frames.girder, "wren", 200, 60);
        const metal = cells(paths.sheet);
        expect(metal.has("0,15")).toBe(true);
        expect(metal.has("99,15")).toBe(true);
        expect(paths.backing).toBeUndefined();
    });

    it("copes with elements too small to hold the frame", () => {
        for (const recipe of Object.values(frames))
            for (const size of [1, 8, 30])
                expect(() => make(recipe, "wren", size, size)).not.toThrow();
    });
});

it("invents the same frame for a seed, and different ones for others", () => {
    expect(inventFrame("wren")).toEqual(inventFrame("wren"));
    const kinds = new Set(
        Array.from({ length: 50 }, (_, i) =>
            JSON.stringify(inventFrame(`${i}`)),
        ),
    );
    expect(kinds.size).toBe(50);
    expect(inventFrame("wren", "box").shape).toBe("box");
});
