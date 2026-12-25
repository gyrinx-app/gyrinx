import { useId, useMemo } from "react";
import { generateTexture } from "./engine";
import { generateFrame } from "./frame-engine";
import type { FrameRecipe } from "./frames";
import { InkPaths, PixelSvg, useSize, type Size } from "./layer";
import { every, type Recipe } from "./recipes";

export type PixelFrameProps = {
    /** A stable value such as a fighter ID. It fixes the pattern for good. */
    seed: string;
    recipe: FrameRecipe;
    /** A texture for the opening. The frame ignores its edges. */
    fill?: Recipe;
    /** Size to draw before measuring, in CSS pixels, for a server. */
    initialSize?: Size;
};

/**
 * Draws a metal frame around the inside of its nearest `n26-texture-host`
 * ancestor. Pad the host by `frameInset(recipe)` to keep content in the opening.
 */
export function PixelFrame({
    seed,
    recipe,
    fill,
    initialSize,
}: PixelFrameProps) {
    const { holder, width, height } = useSize(initialSize);
    const clip = useId();
    const frame = useMemo(
        () =>
            width && height
                ? generateFrame({ width, height, seed, recipe })
                : null,
        [width, height, seed, recipe],
    );
    const opening = useMemo(
        () =>
            fill && recipe.backing && width && height
                ? generateTexture({
                      width,
                      height,
                      seed,
                      recipe: { ...fill, edges: every("none") },
                  })
                : null,
        [width, height, seed, fill, recipe.backing],
    );
    const { backing, ...metal } = frame?.paths ?? {};
    return (
        <span
            ref={holder}
            aria-hidden="true"
            className="n26-texture"
            data-metal={recipe.metal}
        >
            {frame && (
                <PixelSvg texture={frame}>
                    {backing && <path data-ink="backing" d={backing} />}
                    {backing && opening && fill && (
                        <>
                            <clipPath id={clip}>
                                <path d={backing} />
                            </clipPath>
                            <g clipPath={`url(#${clip})`}>
                                <g
                                    data-ink-set={fill.ink}
                                    style={{
                                        ["--n26-texture-contrast" as string]:
                                            fill.contrast,
                                    }}
                                    transform={`scale(${opening.pixel / frame.pixel})`}
                                >
                                    <InkPaths texture={opening} />
                                </g>
                            </g>
                        </>
                    )}
                    <InkPaths texture={{ ...frame, paths: metal }} />
                </PixelSvg>
            )}
        </span>
    );
}
