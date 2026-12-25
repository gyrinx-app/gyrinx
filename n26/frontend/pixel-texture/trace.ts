/** Join equal neighbours into rectangles, then write them as relative paths. */
export function trace(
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
