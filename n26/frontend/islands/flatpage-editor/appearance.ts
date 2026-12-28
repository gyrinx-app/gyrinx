export const highlightColours = [
    "yellow",
    "orange",
    "green",
    "blue",
    "violet",
    "pink",
];

export function highlightColour(value: unknown) {
    if (value === true) return "yellow";
    return typeof value === "string" && highlightColours.includes(value)
        ? value
        : undefined;
}

export const mobileWidths = ["100%", "75%", "66%", "50%", "33%", "25%"];

export function mobileClass(width?: string) {
    return width && mobileWidths.includes(width)
        ? "mobile-width-" + width.slice(0, -1)
        : undefined;
}
