import { hash } from "./noise";

export type Dither = "bayer2" | "bayer4" | "bayer8" | "blue" | "random";

function bayer(size: number): Float64Array {
    let matrix = [0];
    for (let n = 1; n < size; n *= 2) {
        const next = new Array<number>(n * n * 4);
        for (let y = 0; y < n; y++)
            for (let x = 0; x < n; x++) {
                const value = matrix[y * n + x] * 4;
                next[y * n * 2 + x] = value;
                next[y * n * 2 + x + n] = value + 2;
                next[(y + n) * n * 2 + x] = value + 3;
                next[(y + n) * n * 2 + x + n] = value + 1;
            }
        matrix = next;
    }
    return Float64Array.from(matrix, (v) => (v + 0.5) / (size * size));
}

/**
 * Rank a tile by repeatedly filling its emptiest cell (the "void" half of
 * void-and-cluster). Only the thresholds tile; the texture they cut does not.
 */
function blueNoise(size: number): Float64Array {
    const count = size * size;
    const falloff = new Float64Array(count);
    for (let y = 0; y < size; y++)
        for (let x = 0; x < size; x++) {
            const dx = Math.min(x, size - x),
                dy = Math.min(y, size - y);
            const spread = 1 + (dx * dx + dy * dy) / 7;
            falloff[y * size + x] = 1 / (spread * spread * spread * spread);
        }
    const energy = new Float64Array(count);
    for (let i = 0; i < count; i++) energy[i] = hash(i, 0, 9173) * 1e-3;
    const rank = new Float64Array(count);
    const used = new Uint8Array(count);
    for (let step = 0; step < count; step++) {
        let best = -1;
        for (let i = 0; i < count; i++)
            if (!used[i] && (best < 0 || energy[i] < energy[best])) best = i;
        used[best] = 1;
        rank[best] = (step + 0.5) / count;
        const bx = best % size,
            by = (best - bx) / size;
        for (let y = 0; y < size; y++) {
            const row = ((y - by + size) % size) * size;
            for (let x = 0; x < size; x++)
                energy[y * size + x] += falloff[row + ((x - bx + size) % size)];
        }
    }
    return rank;
}

const sizes = { bayer2: 2, bayer4: 4, bayer8: 8, blue: 32 };
const tiles = new Map<Dither, Float64Array>();

/** The level a cell's tone must exceed to be inked. */
export function thresholds(dither: Dither, seed: number) {
    if (dither === "random")
        return (x: number, y: number) => hash(x, y, seed ^ 0x5bd1e995);
    const size = sizes[dither];
    let tile = tiles.get(dither);
    if (!tile) {
        tile = dither === "blue" ? blueNoise(size) : bayer(size);
        tiles.set(dither, tile);
    }
    const mask = size - 1;
    return (x: number, y: number) => tile[(y & mask) * size + (x & mask)];
}
