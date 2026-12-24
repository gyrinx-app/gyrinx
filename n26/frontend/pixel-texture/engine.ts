import { thresholds } from "./dither";
import {
    addNoise,
    clamp,
    cloudRow,
    hash,
    seedFrom,
    smoothstep,
    valueNoise,
} from "./noise";
import type { EdgeStyle, Recipe, Side } from "./recipes";

/**
 * Inks in paint order. Tones lie over whatever colour the element already has.
 * "sheet" is the element's own shape, drawn only when an edge style cuts it.
 */
export const inks = [
    "shadow",
    "sheet",
    "light",
    "shade",
    "stain",
    "deep",
    "fibre",
    "outline",
] as const;
export type Ink = (typeof inks)[number];

export type Texture = {
    /** Size in texture pixels, without the margin. */
    columns: number;
    rows: number;
    /** Texture pixels drawn outside the element on every side, for shadows. */
    margin: number;
    pixel: number;
    /** SVG path data for each ink in use. One unit is one texture pixel. */
    paths: Partial<Record<Ink, string>>;
};

const code = Object.fromEntries(inks.map((ink, i) => [ink, i + 1])) as Record<
    Ink,
    number
>;
const sides: Side[] = ["top", "right", "bottom", "left"];

/** Join equal neighbours into rectangles, then write them as relative paths. */
function trace(
    cells: Uint8Array,
    width: number,
    height: number,
    value: number,
    offset: number,
): string {
    const taken = new Uint8Array(cells.length);
    let path = "",
        penX = 0,
        penY = 0;
    for (let y = 0; y < height; y++)
        for (let x = 0; x < width; x++) {
            const start = y * width + x;
            if (cells[start] !== value || taken[start]) continue;
            let run = 1;
            while (
                x + run < width &&
                cells[start + run] === value &&
                !taken[start + run]
            )
                run++;
            let drop = 1;
            grow: while (y + drop < height) {
                const row = start + drop * width;
                for (let i = 0; i < run; i++)
                    if (cells[row + i] !== value || taken[row + i]) break grow;
                drop++;
            }
            for (let i = 0; i < drop; i++)
                taken.fill(1, start + i * width, start + i * width + run);
            // A closed subpath leaves the pen at its first corner.
            const px = x - offset,
                py = y - offset;
            path += `m${px - penX} ${py - penY}h${run}v${drop}h${-run}z`;
            penX = px;
            penY = py;
            x += run - 1;
        }
    return path;
}

/** How far an edge bites into the element at one point along its length. */
function bite(style: EdgeStyle, at: number, recipe: Recipe, seed: number) {
    const { edgeDepth: depth, edgeScale: scale } = recipe;
    switch (style) {
        case "torn": {
            const ragged =
                valueNoise(at / scale, 0.5, seed) * 0.6 +
                valueNoise((at / scale) * 2.6, 3.5, seed) * 0.4;
            return Math.floor(
                smoothstep(0.15, 0.85, ragged) * depth +
                    hash(at, 3, seed) * Math.min(1.6, depth),
            );
        }
        case "burnt": {
            const scoop = valueNoise(at / scale, 0.5, seed);
            return Math.floor(
                scoop * scoop * depth + valueNoise(at / 2.5, 7.5, seed) * 2,
            );
        }
        case "chipped": {
            const knock = valueNoise(at / scale, 0.5, seed);
            return Math.floor(
                smoothstep(0.6, 0.95, knock) * (depth + 0.99) +
                    (knock > 0.62 ? hash(at >> 1, 5, seed) : 0),
            );
        }
        case "stamp": {
            const period = Math.max(4, Math.round(scale));
            const radius = period * 0.32;
            const from = (((at % period) + period) % period) + 0.5 - period / 2;
            const inside = radius * radius - from * from;
            return inside > 0 ? Math.round(Math.sqrt(inside)) : 0;
        }
        default:
            return 0;
    }
}

/** Marks that strokes leave on the grid, drawn over the dithered tones. */
type Stroke = (
    x: number,
    y: number,
    ink: "light" | "shade" | "deep",
    amount: number,
) => void;

/**
 * Visit seeded points on an endless grid of blocks. A block's contents do not
 * depend on the element's size, so resizing reveals more of the same texture.
 */
function scatter(
    columns: number,
    rows: number,
    block: number,
    reach: number,
    seed: number,
    visit: (x: number, y: number, random: (n: number) => number) => void,
) {
    const around = Math.ceil(reach / block);
    for (let by = -around; by * block < rows + reach; by++)
        for (let bx = -around; bx * block < columns + reach; bx++) {
            const own = Math.floor(hash(bx, by, seed) * 0x7fffffff);
            const random = (n: number) => hash(n, 11, own);
            visit((bx + random(0)) * block, (by + random(1)) * block, random);
        }
}

function drawFibres(
    columns: number,
    rows: number,
    amount: number,
    seed: number,
    mark: Stroke,
) {
    scatter(columns, rows, 11, 20, seed, (x, y, random) => {
        if (random(2) > amount) return;
        const ink = random(3) < 0.55 ? "shade" : "light";
        const length = 4 + Math.floor(random(4) * 12);
        let dx = random(5) * 2 - 1,
            dy = random(6) * 2 - 1;
        const longest = Math.max(Math.abs(dx), Math.abs(dy), 0.01);
        dx /= longest;
        dy /= longest;
        const bend = (random(7) - 0.5) * 0.16;
        for (let i = 0; i < length; i++) {
            mark(Math.floor(x), Math.floor(y), ink, amount);
            x += dx;
            y += dy;
            dx = Math.max(-1, Math.min(1, dx - dy * bend));
            dy = Math.max(-1, Math.min(1, dy + dx * bend));
        }
    });
}

function drawScratches(
    columns: number,
    rows: number,
    amount: number,
    seed: number,
    mark: Stroke,
) {
    // One prevailing direction reads as handling; the odd stray keeps it rough.
    const lean = hash(1, 1, seed) * 1.2 - 0.6;
    scatter(columns, rows, 30, 64, seed, (x, y, random) => {
        if (random(2) > amount) return;
        const length = 10 + Math.floor(random(3) * random(3) * 50);
        const slope = random(4) < 0.2 ? random(5) * 4 - 2 : lean;
        const steep = Math.abs(slope) > 1;
        for (let i = 0; i < length; i++) {
            const px = Math.floor(x + (steep ? i / slope : i));
            const py = Math.floor(y + (steep ? i : i * slope));
            const ends = Math.min(i, length - 1 - i);
            if (ends < 3 && random(20 + i) < 0.4) continue;
            mark(px, py, ends > length / 4 ? "deep" : "shade", amount);
            mark(px, py + 1, "light", amount);
        }
    });
}

function drawChips(
    columns: number,
    rows: number,
    amount: number,
    seed: number,
    mark: Stroke,
) {
    scatter(columns, rows, 13, 10, seed, (x, y, random) => {
        if (random(2) > amount) return;
        // Most chips are a pixel or two; a few are large flakes.
        const size = random(3) * random(3) * random(4);
        const radius = 0.6 + size * 7;
        const own = Math.floor(random(5) * 1e6);
        const slant = random(6) * 1.6 - 0.8;
        const reach = Math.ceil(radius * 1.6) + 1;
        const depth = (cx: number, cy: number) => {
            const along = cx + cy * slant;
            const far = along * along * 0.55 + cy * cy;
            const ragged = 0.35 + valueNoise(cx / 2.2, cy / 2.2, own) * 1.5;
            return radius * radius * ragged - far;
        };
        for (let cy = -reach; cy <= reach; cy++)
            for (let cx = -reach; cx <= reach; cx++) {
                const px = Math.floor(x) + cx,
                    py = Math.floor(y) + cy;
                if (depth(cx, cy) > 0) {
                    // The upper lip casts a shadow into the flake.
                    const lip =
                        depth(cx, cy - 1) <= 0 || depth(cx - 1, cy) <= 0;
                    mark(px, py, lip || radius < 2 ? "deep" : "shade", amount);
                } else if (depth(cx, cy - 1) > 0) mark(px, py, "light", amount);
            }
    });
}

function drawCreases(
    columns: number,
    rows: number,
    amount: number,
    seed: number,
    mark: Stroke,
) {
    const spacing = 92;
    for (const upright of [true, false]) {
        const across = upright ? columns : rows,
            along = upright ? rows : columns;
        for (let n = 0; n * spacing < across + spacing; n++) {
            const own = seed + n * 7 + (upright ? 0 : 5000);
            if (hash(n, 1, own) > 0.35 + amount * 0.65) continue;
            const start = Math.floor(
                (n + 0.2 + hash(n, 2, own) * 0.6) * spacing,
            );
            for (let i = 0; i < along; i++) {
                const at =
                    start +
                    Math.round((valueNoise(i / 30, 0.5, own) - 0.5) * 5);
                const faded = valueNoise(i / 9, 3.5, own);
                const put = (offset: number, ink: "light" | "shade") =>
                    upright
                        ? mark(at + offset, i, ink, amount)
                        : mark(i, at + offset, ink, amount);
                if (faded > 0.28) put(0, "shade");
                if (faded > 0.45) put(1, "light");
                if (faded > 0.72) put(-1, "shade");
            }
        }
    }
}

export type TextureOptions = {
    /** Size of the element, in CSS pixels. */
    width: number;
    height: number;
    /** Any text. The same seed, recipe and size always give the same pixels. */
    seed: string;
    recipe: Recipe;
};

export function generateTexture({
    width,
    height,
    seed: text,
    recipe,
}: TextureOptions): Texture {
    const { pixel, edges } = recipe;
    const shaped = sides.some((side) => edges[side] !== "none");
    // A shaped element must end where its box does. A background is cropped.
    const measure = shaped ? Math.round : Math.ceil;
    const columns = Math.max(1, measure(width / pixel));
    const rows = Math.max(1, measure(height / pixel));
    const margin = shaped ? Math.max(0, Math.round(recipe.shadow)) : 0;
    const gridWidth = columns + margin * 2,
        gridHeight = rows + margin * 2;
    const seed = seedFrom(text);
    const threshold = thresholds(recipe.dither, seed);

    // 1. The outline: how deep each cell sits behind the cut edge.
    const depth = new Float32Array(shaped ? columns * rows : 0);
    const nearest = new Uint8Array(depth.length);
    if (shaped) {
        const profile = sides.map((side, i) => {
            const length = side === "top" || side === "bottom" ? columns : rows;
            return Int16Array.from({ length }, (_, at) =>
                bite(edges[side], at, recipe, seed + 101 * (i + 1)),
            );
        });
        for (let y = 0; y < rows; y++)
            for (let x = 0; x < columns; x++) {
                const gaps = [y, columns - 1 - x, rows - 1 - y, x];
                let least = Infinity,
                    from = 0;
                for (let i = 0; i < 4; i++) {
                    if (edges[sides[i]] === "none") continue;
                    let gap = gaps[i] - profile[i][i % 2 ? y : x];
                    if (
                        edges[sides[i]] === "dissolve" &&
                        (gaps[i] + 0.5) / (recipe.edgeDepth + 1) <
                            threshold(x, y)
                    )
                        gap = -1;
                    if (gap < least) {
                        least = gap;
                        from = i;
                    }
                }
                depth[y * columns + x] = least;
                nearest[y * columns + x] = from;
            }
    }
    const inside = (x: number, y: number): boolean => {
        if (!shaped) return true;
        // An uncut side continues past the box, so it casts no outline.
        if (y < 0) return edges.top === "none" && inside(x, 0);
        if (y >= rows) return edges.bottom === "none" && inside(x, rows - 1);
        if (x < 0) return edges.left === "none" && inside(0, y);
        if (x >= columns)
            return edges.right === "none" && inside(columns - 1, y);
        return depth[y * columns + x] >= 0;
    };

    // 2. The tones.
    const power = recipe.strength;
    const cells = new Uint8Array(gridWidth * gridHeight);
    const cell = (x: number, y: number) =>
        (y + margin) * gridWidth + x + margin;
    const fadeSpan =
        (recipe.fade === "left" || recipe.fade === "right" ? columns : rows) *
        Math.max(0.02, recipe.fadeLength);
    const fadeAt = (x: number, y: number) => {
        switch (recipe.fade) {
            case "top":
                return clamp(1 - y / fadeSpan);
            case "bottom":
                return clamp(1 - (rows - 1 - y) / fadeSpan);
            case "left":
                return clamp(1 - x / fadeSpan);
            case "right":
                return clamp(1 - (columns - 1 - x) / fadeSpan);
            default:
                return 1;
        }
    };
    const scale = Math.max(2, recipe.scale);
    const period = Math.max(2, Math.round(recipe.stripeWidth)) * 2;
    const wearReach = Math.max(4, Math.min(26, Math.min(columns, rows) * 0.35));

    const patches = new Float64Array(columns),
        streaks = new Float64Array(columns),
        spills = new Float64Array(columns);

    for (let y = 0; y < rows; y++) {
        if (recipe.mottle) cloudRow(patches, y, scale, seed);
        if (recipe.stains) cloudRow(spills, y, scale * 1.3, seed + 41);
        if (recipe.brushed) {
            streaks.fill(0);
            addNoise(streaks, {
                step: 1 / 37,
                y: y * 0.9,
                seed: seed + 31,
                weight: 0.6,
            });
            addNoise(streaks, {
                step: 1 / 9,
                y: y * 1.7,
                seed: seed + 32,
                weight: 0.4,
            });
        }
        for (let x = 0; x < columns; x++) {
            if (!inside(x, y)) continue;
            const fade = fadeAt(x, y) * power;
            if (fade <= 0) continue;
            let dark = recipe.wash,
                stain = 0;
            if (recipe.mottle)
                dark += recipe.mottle * smoothstep(0.38, 0.82, patches[x]);
            if (recipe.brushed)
                dark += recipe.brushed * smoothstep(0.4, 0.9, streaks[x]) * 1.4;
            if (recipe.stains) {
                // Darkest at the rim, as a dried spill is.
                const edge = 0.64 - recipe.stains * 0.16;
                const rim = Math.abs(spills[x] - edge - 0.03);
                stain +=
                    recipe.stains *
                    (smoothstep(edge - 0.03, edge + 0.04, spills[x]) * 0.4 +
                        (1 - smoothstep(0, 0.035, rim)) * 0.35);
            }
            const gap = Math.min(x, y, columns - 1 - x, rows - 1 - y);
            if (recipe.wear && gap < wearReach * 1.4) {
                const patch = valueNoise(x / 11, y / 11, seed + 51);
                stain +=
                    recipe.wear *
                    (1 - smoothstep(0, wearReach * (0.4 + patch), gap)) *
                    0.9;
            }
            if (recipe.stripes && (x + y) % period < period / 2)
                dark += recipe.stripes;
            if (recipe.grain) {
                const speck = hash(x, y, seed + 61);
                if (speck < recipe.grain * 0.05) dark += 0.5;
                else if (speck > 1 - recipe.grain * 0.035) dark -= 2;
            }
            const cut = threshold(x, y);
            dark *= fade;
            stain *= fade;
            let ink = 0;
            if (dark > 1 + cut || dark * stain > 0.5 + cut) ink = code.deep;
            else if (stain > cut) ink = code.stain;
            else if (dark > cut) ink = code.shade;
            else if (dark < -1) ink = code.light;
            cells[cell(x, y)] = ink;
        }
    }

    // 3. Strokes and chips, which are drawn rather than dithered.
    const mark: Stroke = (x, y, ink, amount) => {
        if (x < 0 || y < 0 || x >= columns || y >= rows || !inside(x, y))
            return;
        const visible = fadeAt(x, y) * power * (0.7 + amount * 0.5);
        if (visible <= threshold(x, y)) return;
        if (ink === "light" && cells[cell(x, y)] === code.deep) return;
        cells[cell(x, y)] = code[ink];
    };
    if (recipe.fibres)
        drawFibres(columns, rows, recipe.fibres, seed + 71, mark);
    if (recipe.creases)
        drawCreases(columns, rows, recipe.creases, seed + 81, mark);
    if (recipe.scratches)
        drawScratches(columns, rows, recipe.scratches, seed + 91, mark);
    if (recipe.chips) drawChips(columns, rows, recipe.chips, seed + 95, mark);

    // 4. What the cut leaves behind: pale fibres, char, outline and shadow.
    const sheet = new Uint8Array(shaped ? cells.length : 0);
    if (shaped) {
        for (let y = 0; y < rows; y++)
            for (let x = 0; x < columns; x++) {
                if (!inside(x, y)) continue;
                const at = cell(x, y);
                sheet[at] = 1;
                const deep = depth[y * columns + x];
                const side = nearest[y * columns + x];
                const style = edges[sides[side]];
                const along = side % 2 ? y : x;
                const rim =
                    !inside(x, y - 1) ||
                    !inside(x + 1, y) ||
                    !inside(x, y + 1) ||
                    !inside(x - 1, y);
                if (style === "torn") {
                    const lip =
                        valueNoise(along / 5, side + 0.5, seed + 111) *
                        Math.min(4, recipe.edgeDepth);
                    if (rim || deep < lip) cells[at] = code.fibre;
                    else if (deep < lip + 1 && threshold(x, y) < 0.6)
                        cells[at] = code.shade;
                } else if (style === "burnt") {
                    const char = 1 - deep / (recipe.edgeDepth * 1.3);
                    if (rim || char > 0.75 + threshold(x, y) * 0.25)
                        cells[at] = code.outline;
                    else if (char > 0.3 + threshold(x, y) * 0.55)
                        cells[at] = code.deep;
                    else if (char * 1.3 + 0.1 > threshold(x, y))
                        cells[at] = code.stain;
                } else if (style === "chipped" && rim && !recipe.outline) {
                    cells[at] = inside(x, y - 1) ? code.deep : code.light;
                }
                if (recipe.outline && rim) cells[at] = code.outline;
            }
        for (let y = -margin; y < rows + margin; y++)
            for (let x = -margin; x < columns + margin; x++) {
                if (inside(x, y)) continue;
                for (let step = 1; step <= margin; step++) {
                    const sx = x - (step >> 1),
                        sy = y - step;
                    const within =
                        sx >= 0 && sy >= 0 && sx < columns && sy < rows;
                    if (!within || !inside(sx, sy)) continue;
                    if (1 - (step - 1) / margin > threshold(x, y))
                        cells[cell(x, y)] = code.shadow;
                    break;
                }
            }
    }

    const paths: Texture["paths"] = {};
    for (const ink of inks) {
        const path =
            ink === "sheet"
                ? trace(sheet, gridWidth, gridHeight, 1, margin)
                : trace(cells, gridWidth, gridHeight, code[ink], margin);
        if (path) paths[ink] = path;
    }
    return { columns, rows, margin, pixel, paths };
}
