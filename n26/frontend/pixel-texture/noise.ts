/**
 * Seeded noise made only from integer hashing, addition, multiplication and
 * floor. Math.sin, Math.pow and Math.exp may differ in their last digit between
 * browsers, which would move pixels, so nothing here may use them.
 */

/** Turn a fighter ID, or any other text, into a 32-bit seed. */
export function seedFrom(text: string): number {
    let hash = 0x811c9dc5;
    for (let i = 0; i < text.length; i++)
        hash = Math.imul(hash ^ text.charCodeAt(i), 0x01000193);
    return hash >>> 0;
}

/** A repeatable value from 0 up to 1 for one cell of an endless grid. */
export function hash(x: number, y: number, seed: number): number {
    let h = seed ^ Math.imul(x, 0x27d4eb2d) ^ Math.imul(y, 0x165667b1);
    h = Math.imul(h ^ (h >>> 15), 0x85ebca6b);
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
    return ((h ^ (h >>> 16)) >>> 0) / 0x100000000;
}

export const clamp = (value: number) => (value < 0 ? 0 : value > 1 ? 1 : value);

export function smoothstep(from: number, to: number, value: number) {
    const t = clamp((value - from) / (to - from));
    return t * t * (3 - 2 * t);
}

export function valueNoise(x: number, y: number, seed: number): number {
    const left = Math.floor(x),
        top = Math.floor(y);
    let u = x - left,
        v = y - top;
    u = u * u * (3 - 2 * u);
    v = v * v * (3 - 2 * v);
    const a = hash(left, top, seed),
        b = hash(left + 1, top, seed),
        c = hash(left, top + 1, seed),
        d = hash(left + 1, top + 1, seed);
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}

/**
 * Add a row of value noise to `row`. Hashing only when the row crosses into a
 * new noise square keeps large textures quick.
 */
export function addNoise(
    row: Float64Array,
    { step, y, seed, weight }: Record<"step" | "y" | "seed" | "weight", number>,
) {
    const top = Math.floor(y);
    let v = y - top;
    v = v * v * (3 - 2 * v);
    const side = (x: number) => {
        const above = hash(x, top, seed);
        return above + (hash(x, top + 1, seed) - above) * v;
    };
    let square = 0,
        left = side(0),
        right = side(1);
    for (let i = 0; i < row.length; i++) {
        const x = i * step,
            at = Math.floor(x);
        if (at !== square) {
            left = at === square + 1 ? right : side(at);
            right = side(at + 1);
            square = at;
        }
        const u = x - at;
        row[i] += (left + (right - left) * u * u * (3 - 2 * u)) * weight;
    }
}

const octaves = [
    [1, 0.57],
    [2.03, 0.29],
    [4.11, 0.14],
];

/** Three octaves of noise: broad patches broken up by smaller ones. */
export function cloudRow(
    row: Float64Array,
    y: number,
    scale: number,
    seed: number,
) {
    row.fill(0);
    octaves.forEach(([detail, weight], i) =>
        addNoise(row, {
            step: detail / scale,
            y: (y * detail) / scale,
            seed: seed + i,
            weight,
        }),
    );
}
