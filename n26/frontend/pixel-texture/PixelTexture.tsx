import { useMemo, type CSSProperties } from "react";
import { generateTexture } from "./engine";
import { PixelSvg, useSize, type Size } from "./layer";
import { overhang, type Recipe } from "./recipes";

const sides = ["top", "right", "bottom", "left"] as const;

export type PixelTextureProps = {
    /** A stable value such as a fighter ID. It fixes the pattern for good. */
    seed: string;
    recipe: Recipe;
    /** Override the amount of pattern for this surface. */
    strength?: number;
    /** Override ink opacity without moving any pixels. */
    contrast?: number;
    /** Fraction of the surface covered by the recipe's directional fade. */
    fadeLength?: number;
    /**
     * Size to draw before the element has been measured, in CSS pixels. Pass it
     * when rendering on the server; the surplus is cropped.
     */
    initialSize?: Size;
    /**
     * Cut edges sit outside the element by default, so they never cross its
     * content. Keep them inside where the element cannot overlap anything.
     */
    contained?: boolean;
};

/**
 * Fills its nearest `n26-texture-host` ancestor, behind the content. The SVG is
 * inline so its inks follow the page theme and it prints without background
 * graphics turned on.
 */
export function PixelTexture({
    seed,
    recipe,
    strength = recipe.strength,
    contrast = recipe.contrast,
    fadeLength = recipe.fadeLength,
    initialSize,
    contained = false,
}: PixelTextureProps) {
    const { holder, width, height } = useSize(initialSize);
    const texture = useMemo(
        () =>
            width && height
                ? generateTexture({
                      width,
                      height,
                      seed,
                      recipe: { ...recipe, strength, fadeLength },
                  })
                : null,
        [width, height, seed, recipe, strength, fadeLength],
    );
    const shaped = Boolean(texture?.paths.sheet);
    return (
        <span
            ref={holder}
            aria-hidden="true"
            className="n26-texture"
            data-ink-set={recipe.ink}
            data-shaped={shaped || undefined}
            style={
                {
                    "--n26-texture-contrast": contrast,
                    ...(!contained &&
                        Object.fromEntries(
                            sides
                                .filter((side) => overhang(recipe, side))
                                .map((side) => [side, -overhang(recipe, side)]),
                        )),
                } as CSSProperties
            }
        >
            {texture && <PixelSvg texture={texture} />}
        </span>
    );
}
