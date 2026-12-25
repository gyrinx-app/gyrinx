import { thresholds } from "./dither";
import type { Texture } from "./engine";
import type { FrameRecipe } from "./frames";
import {
    clamp,
    cloudRow,
    hash,
    seedFrom,
    smoothstep,
    valueNoise,
} from "./noise";
import { trace } from "./trace";

/** A point on an outline, with the direction that faces away from the frame. */
type Anchor = { x: number; y: number; nx: number; ny: number };
type Point = [x: number, y: number];

/**
 * Sine and cosine of a whole turn, from arithmetic alone. Math.sin can differ
 * between browsers in its last digit, which would move pixels.
 */
function direction(turn: number): Point {
    const sine = (part: number) => {
        let t = part - Math.floor(part);
        const sign = t >= 0.5 ? -1 : 1;
        if (t >= 0.5) t -= 0.5;
        if (t > 0.25) t = 0.5 - t;
        const a = t * 6.283185307179586,
            b = a * a;
        return (
            sign *
            a *
            (1 - (b / 6) * (1 - (b / 20) * (1 - (b / 42) * (1 - b / 72))))
        );
    };
    return [sine(turn), -sine(turn + 0.25)];
}

type Outline = {
    /** Distance inside the outline, negative outside it. */
    depth: (x: number, y: number) => number;
    /** Evenly spaced points on the outline, moved inwards by `inset`. */
    walk: (gap: number, inset: number, start?: number) => Anchor[];
};

function polygon(points: Point[]): Outline {
    const lines = points.map(([ax, ay], i) => {
        const [bx, by] = points[(i + 1) % points.length];
        const length = Math.sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay));
        // Points run clockwise, so the outward side is on the left.
        return {
            ax,
            ay,
            bx,
            by,
            length,
            nx: (by - ay) / length,
            ny: (ax - bx) / length,
        };
    });
    const depth = (x: number, y: number) => {
        let least = Infinity;
        for (const { ax, ay, nx, ny } of lines)
            least = Math.min(least, (ax - x) * nx + (ay - y) * ny);
        return least;
    };
    return {
        depth,
        walk: (gap, inset) =>
            lines.flatMap(({ ax, ay, bx, by, length, nx, ny }) => {
                // Skip corners too short to hold a mark.
                if (length < gap * 0.45) return [];
                const count = Math.max(1, Math.round(length / gap));
                return Array.from({ length: count }, (_, i) => {
                    const t = (i + 0.5) / count;
                    return {
                        x: ax + (bx - ax) * t - nx * inset,
                        y: ay + (by - ay) * t - ny * inset,
                        nx,
                        ny,
                    };
                });
            }),
    };
}

function outlineFor(
    recipe: FrameRecipe,
    columns: number,
    rows: number,
    inset: number,
): Outline {
    const middleX = columns / 2,
        middleY = rows / 2;
    const radius = Math.max(1, Math.min(middleX, middleY) - inset);
    switch (recipe.shape) {
        case "ring":
            return {
                depth: (x, y) =>
                    radius -
                    Math.sqrt(
                        (x - middleX) * (x - middleX) +
                            (y - middleY) * (y - middleY),
                    ),
                walk: (gap, within, start = 0) => {
                    const reach = Math.max(0, radius - within);
                    const count = Math.max(
                        1,
                        Math.round((radius * 6.283185307179586) / gap),
                    );
                    return Array.from({ length: count }, (_, i) => {
                        const [nx, ny] = direction((i + start) / count);
                        return {
                            x: middleX + nx * reach,
                            y: middleY + ny * reach,
                            nx,
                            ny,
                        };
                    });
                },
            };
        case "hexagon":
            return polygon(
                Array.from({ length: 6 }, (_, i): Point => {
                    const [x, y] = direction((i + 0.5) / 6);
                    return [middleX + x * radius, middleY + y * radius];
                }),
            );
        case "bar": {
            const top = middleY - recipe.band / 2;
            return {
                depth: (_, y) => y - top,
                walk: (gap, within) =>
                    Array.from(
                        { length: Math.ceil(columns / gap) + 1 },
                        (_, i) => ({
                            x: (i + 0.5) * gap,
                            y: top + within,
                            nx: 0,
                            ny: -1,
                        }),
                    ),
            };
        }
        default: {
            const left = inset,
                top = inset,
                right = Math.max(inset + 1, columns - inset),
                bottom = Math.max(inset + 1, rows - inset);
            if (recipe.shape === "box")
                return polygon([
                    [left, top],
                    [right, top],
                    [right, bottom],
                    [left, bottom],
                ]);
            const cut = Math.min(
                recipe.band * 1.8,
                (right - left) / 3,
                (bottom - top) / 3,
            );
            return polygon([
                [left + cut, top],
                [right - cut, top],
                [right, top + cut],
                [right, bottom - cut],
                [right - cut, bottom],
                [left + cut, bottom],
                [left, bottom - cut],
                [left, top + cut],
            ]);
        }
    }
}

const none = 0,
    metal = 1,
    backing = 2;

export type FrameOptions = {
    /** Size of the element, in CSS pixels. */
    width: number;
    height: number;
    /** Any text. The same seed, recipe and size always give the same pixels. */
    seed: string;
    recipe: FrameRecipe;
};

export function generateFrame({
    width,
    height,
    seed: text,
    recipe,
}: FrameOptions): Texture {
    const { pixel, band, irregular, lugDepth, lugSide } = recipe;
    const columns = Math.max(1, Math.round(width / pixel)),
        rows = Math.max(1, Math.round(height / pixel));
    const seed = seedFrom(text) ^ 0x1f83d9ab;
    const threshold = thresholds(recipe.dither, seed);
    const size = columns * rows;
    const kind = new Uint8Array(size);
    /** Height of the metal, which decides how light falls on it. */
    const relief = new Float32Array(size);
    /** Marks cut or printed over the lit surface. */
    const mark = new Uint8Array(size);
    const inkCode = {
        shadow: 1,
        light: 2,
        shade: 3,
        stain: 4,
        deep: 5,
        fibre: 7,
        etching: 8,
        outline: 6,
    };

    const outer = lugSide === "inside" ? 0 : lugDepth;
    const outline = outlineFor(
        recipe,
        columns,
        rows,
        outer + recipe.shadow + 0.5,
    );
    const isBar = recipe.shape === "bar";

    /** Visit cells around an anchor, measured along and out from the outline. */
    const around = (
        { x, y, nx, ny }: Anchor,
        reach: number,
        visit: (at: number, along: number, out: number) => void,
    ) => {
        const span = Math.ceil(reach) + 1;
        for (
            let cy = Math.max(0, Math.floor(y) - span);
            cy <= Math.min(rows - 1, Math.floor(y) + span);
            cy++
        )
            for (
                let cx = Math.max(0, Math.floor(x) - span);
                cx <= Math.min(columns - 1, Math.floor(x) + span);
                cx++
            ) {
                const dx = cx + 0.5 - x,
                    dy = cy + 0.5 - y;
                visit(cy * columns + cx, dy * nx - dx * ny, dx * nx + dy * ny);
            }
    };

    // 1. The band and its opening. Damage eats into both edges.
    const bevel = Math.min(2.5, band / 2);
    for (let y = 0; y < rows; y++)
        for (let x = 0; x < columns; x++) {
            const at = y * columns + x;
            const depth = outline.depth(x + 0.5, y + 0.5);
            let bite = 0,
                gnaw = 0;
            if (recipe.damage && depth > -1 && depth < band + 1) {
                const reach = recipe.damage * Math.min(4, band * 0.45);
                bite =
                    smoothstep(0.6, 0.95, valueNoise(x / 5, y / 5, seed + 1)) *
                    reach;
                gnaw =
                    smoothstep(0.6, 0.95, valueNoise(x / 5, y / 5, seed + 2)) *
                    reach;
            }
            if (depth >= bite && depth < band - gnaw) {
                kind[at] = metal;
                relief[at] =
                    1 + Math.min(bevel, depth - bite, band - gnaw - depth);
            } else if (!isBar && recipe.backing && depth >= bite)
                kind[at] = backing;
        }

    // 2. Blocks along the edge. The seed decides which are missing or moved.
    if (lugDepth) {
        const place = (inwards: boolean, own: number) => {
            const gap = recipe.lugWidth + recipe.lugGap;
            const turn = irregular ? hash(1, 1, own) * irregular : 0;
            outline.walk(gap, inwards ? band : 0, turn).forEach((anchor, i) => {
                if (hash(i, 2, own) < irregular * 0.3) return;
                const shift =
                    (hash(i, 3, own) - 0.5) * irregular * recipe.lugGap;
                const half =
                    (recipe.lugWidth / 2) *
                    (1 - hash(i, 4, own) * irregular * 0.55);
                const reach =
                    lugDepth * (1 - hash(i, 5, own) * irregular * 0.45);
                const moved = {
                    ...anchor,
                    x: anchor.x - anchor.ny * shift,
                    y: anchor.y + anchor.nx * shift,
                };
                around(moved, half + reach + 2, (at, along, out) => {
                    const beyond = inwards ? -out : out;
                    // Overlap the band to close the gap under a curve.
                    if (
                        Math.abs(along) > half ||
                        beyond > reach ||
                        beyond < -band / 2 ||
                        kind[at] === metal
                    )
                        return;
                    kind[at] = metal;
                    relief[at] =
                        0.4 +
                        Math.min(1.5, half - Math.abs(along), reach - beyond);
                });
            });
        };
        if (lugSide !== "inside") place(false, seed + 11);
        if (lugSide !== "outside") place(true, seed + 12);
    }

    // 3. Seams between plates, then rivets on top.
    if (recipe.plateGap)
        for (const anchor of outline.walk(recipe.plateGap, band / 2, 0.5))
            around(anchor, band, (at, along, out) => {
                if (kind[at] !== metal || Math.abs(out) > band / 2 + 1) return;
                if (Math.abs(along) <= 0.5) mark[at] = inkCode.outline;
                else if (along > 0.5 && along <= 1.5) mark[at] = inkCode.light;
            });
    const sockets = new Uint8Array(size);
    if (recipe.rivetSize)
        outline.walk(recipe.rivetGap, band / 2, 0.5).forEach((anchor, i) => {
            const missing = hash(i, 6, seed) < recipe.damage * 0.25;
            const radius = recipe.rivetSize;
            around(anchor, radius + 2, (at, along, out) => {
                if (kind[at] !== metal) return;
                const far = Math.sqrt(along * along + out * out);
                if (far <= radius) {
                    if (missing) mark[at] = inkCode.outline;
                    else {
                        // Lit from the top left, like the rest of the frame.
                        const facing =
                            out * (anchor.nx + anchor.ny) +
                            along * (anchor.nx - anchor.ny);
                        mark[at] =
                            facing < -radius * 0.35
                                ? inkCode.fibre
                                : facing > radius * 0.75
                                  ? inkCode.deep
                                  : inkCode.light;
                    }
                } else if (far <= radius + 1) {
                    sockets[at] = 1;
                    mark[at] = none;
                }
            });
        });

    // 4. Rings of marks inside the opening, each in a style the seed picks.
    if (!isBar) {
        let within = band + 4 + (lugSide === "outside" ? 0 : lugDepth);
        for (let ring = 0; ring < recipe.rings; ring++) {
            const own = seed + 31 + ring * 5;
            const style = Math.floor(hash(ring, 7, own) * 4);
            const gap = 4 + Math.floor(hash(ring, 8, own) * 7);
            const long = style === 1 ? 3 : style === 3 ? 2 : 0;
            const draw = (at: number) => {
                if (kind[at] !== backing) return;
                const x = at % columns,
                    y = (at - x) / columns;
                // Printed marks wear away in patches.
                const worn = valueNoise(x / 9, y / 9, own);
                if (worn + 0.35 > threshold(x, y)) mark[at] = inkCode.etching;
            };
            if (style === 0)
                for (let at = 0; at < size; at++) {
                    if (kind[at] !== backing) continue;
                    const x = at % columns;
                    const depth = outline.depth(
                        x + 0.5,
                        (at - x) / columns + 0.5,
                    );
                    if (Math.abs(depth - within) < 0.55) draw(at);
                }
            else
                for (const [i, anchor] of outline
                    .walk(style === 2 ? gap + 5 : gap, within)
                    .entries()) {
                    const tall = style === 1 && i % 5 === 0 ? 2 : 0;
                    around(anchor, 6, (at, along, out) => {
                        const hit =
                            style === 1
                                ? // Ticks, with every fifth one longer.
                                  Math.abs(along) <= 0.5 &&
                                  out <= 0.5 &&
                                  out > -long - tall
                                : style === 2
                                  ? // Dashes.
                                    Math.abs(out) <= 0.6 &&
                                    Math.abs(along) <= gap / 2
                                  : // Dots.
                                    along * along + out * out <= 1.7;
                        if (hit) draw(at);
                    });
                }
            within += 5 + long;
        }
    }

    // 5. Light from the top left, noise and rust, dithered into the inks.
    const base = kind;
    const cells = new Uint8Array(size);
    const isMetal = (x: number, y: number) =>
        x >= 0 &&
        y >= 0 &&
        x < columns &&
        y < rows &&
        base[y * columns + x] === metal;
    // A bar carries on past the element, so its ends cast no light or outline.
    const edgeless = (x: number, y: number) =>
        isMetal(isBar ? Math.max(0, Math.min(columns - 1, x)) : x, y);
    const heightAt = (x: number, y: number) => {
        const cx = isBar ? Math.max(0, Math.min(columns - 1, x)) : x;
        return isMetal(cx, y) ? relief[y * columns + cx] : 0;
    };
    const patches = new Float64Array(columns),
        spots = new Float64Array(columns);
    for (let y = 0; y < rows; y++) {
        cloudRow(patches, y, 16, seed + 21);
        if (recipe.rust) cloudRow(spots, y, 13, seed + 24);
        for (let x = 0; x < columns; x++) {
            const at = y * columns + x;
            const cut = threshold(x, y);
            if (base[at] === metal) {
                if (
                    recipe.outline &&
                    !(
                        edgeless(x - 1, y) &&
                        edgeless(x + 1, y) &&
                        edgeless(x, y - 1) &&
                        edgeless(x, y + 1)
                    )
                ) {
                    cells[at] = inkCode.outline;
                    continue;
                }
                if (mark[at]) {
                    cells[at] = mark[at];
                    continue;
                }
                const slope = heightAt(x + 1, y + 1) - heightAt(x - 1, y - 1);
                let tone = Math.max(-1.5, Math.min(1, slope * 0.38));
                tone -= recipe.mottle * smoothstep(0.35, 0.8, patches[x]);
                tone += (hash(x, y, seed + 22) - 0.5) * 0.35;
                if (sockets[at]) tone -= 0.9;
                const rust =
                    recipe.rust *
                    (smoothstep(
                        0.62 - recipe.rust * 0.16,
                        0.74 - recipe.rust * 0.1,
                        spots[x],
                    ) *
                        1.1 +
                        (sockets[at] ? 0.3 : 0));
                if (tone < -1 - cut) cells[at] = inkCode.deep;
                else if (rust > cut) cells[at] = inkCode.stain;
                else if (tone < -cut) cells[at] = inkCode.shade;
                else if (tone > cut * 0.9 + 0.05) cells[at] = inkCode.light;
                continue;
            }
            for (let step = 1; step <= recipe.shadow; step++)
                if (edgeless(x - step, y - step)) {
                    if (clamp(1.15 - step / (recipe.shadow + 1)) > cut)
                        cells[at] = inkCode.shadow;
                    break;
                }
            if (mark[at] && !cells[at]) cells[at] = mark[at];
        }
    }

    const paths: Texture["paths"] = {};
    const add = (
        ink: keyof Texture["paths"],
        source: Uint8Array,
        value: number,
    ) => {
        const path = trace(source, columns, rows, value, 0);
        if (path) paths[ink] = path;
    };
    add("backing", base, backing);
    add("sheet", base, metal);
    for (const [ink, value] of Object.entries(inkCode))
        add(ink as keyof typeof inkCode, cells, value);
    return { columns, rows, margin: 0, pixel, paths };
}
