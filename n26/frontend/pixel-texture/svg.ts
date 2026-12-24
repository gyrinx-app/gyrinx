import { inks, type Ink, type Texture } from "./engine";

/** Colours for a standalone file, which cannot read the page's variables. */
export type Palette = Partial<Record<Ink, string>>;

/** The texture as a complete SVG file, for a static asset or a download. */
export function toSvg(texture: Texture, palette: Palette): string {
    const { columns, rows, margin, pixel, paths } = texture;
    const width = columns + margin * 2,
        height = rows + margin * 2;
    const body = inks
        .filter((ink) => paths[ink] && palette[ink])
        .map((ink) => `<path fill="${palette[ink]}" d="${paths[ink]}"/>`)
        .join("");
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${width * pixel}" height="${height * pixel}" viewBox="${-margin} ${-margin} ${width} ${height}" shape-rendering="crispEdges">${body}</svg>`;
}

/** The texture as a CSS image. Use it with `background-repeat: no-repeat`. */
export function toCssImage(texture: Texture, palette: Palette): string {
    const svg = toSvg(texture, palette)
        .replaceAll('"', "'")
        .replaceAll("%", "%25")
        .replaceAll("#", "%23")
        .replaceAll("<", "%3C")
        .replaceAll(">", "%3E");
    return `url("data:image/svg+xml,${svg}")`;
}
