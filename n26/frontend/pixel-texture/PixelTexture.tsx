import {
    useLayoutEffect,
    useMemo,
    useRef,
    useState,
    type CSSProperties,
} from "react";
import { generateTexture, inks } from "./engine";
import { overhang, type Recipe } from "./recipes";

const sides = ["top", "right", "bottom", "left"] as const;

export type PixelTextureProps = {
    /** A stable value such as a fighter ID. It fixes the pattern for good. */
    seed: string;
    recipe: Recipe;
    /**
     * Size to draw before the element has been measured, in CSS pixels. Pass it
     * when rendering on the server; the surplus is cropped.
     */
    initialSize?: { width: number; height: number };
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
    initialSize,
    contained = false,
}: PixelTextureProps) {
    const holder = useRef<HTMLSpanElement>(null);
    const [measured, setMeasured] = useState<typeof initialSize>();
    useLayoutEffect(() => {
        const element = holder.current!;
        const measure = () => {
            // Client sizes ignore transforms, so an animated host keeps its texture.
            const width = element.clientWidth,
                height = element.clientHeight;
            setMeasured((old) =>
                old?.width === width && old.height === height
                    ? old
                    : { width, height },
            );
        };
        measure();
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        return () => observer.disconnect();
    }, []);
    const { width = 0, height = 0 } = measured ?? initialSize ?? {};
    const texture = useMemo(
        () =>
            width && height
                ? generateTexture({ width, height, seed, recipe })
                : null,
        [width, height, seed, recipe],
    );
    const margin = texture?.margin ?? 0;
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
                    "--n26-texture-contrast": recipe.contrast,
                    ...(!contained &&
                        Object.fromEntries(
                            sides
                                .filter((side) => overhang(recipe, side))
                                .map((side) => [side, -overhang(recipe, side)]),
                        )),
                } as CSSProperties
            }
        >
            {texture && (
                <svg
                    width={(texture.columns + margin * 2) * texture.pixel}
                    height={(texture.rows + margin * 2) * texture.pixel}
                    viewBox={`${-margin} ${-margin} ${texture.columns + margin * 2} ${texture.rows + margin * 2}`}
                    style={{ margin: -margin * texture.pixel }}
                    shapeRendering="crispEdges"
                    focusable="false"
                >
                    {inks.map(
                        (ink) =>
                            texture.paths[ink] && (
                                <path
                                    key={ink}
                                    data-ink={ink}
                                    d={texture.paths[ink]}
                                />
                            ),
                    )}
                </svg>
            )}
        </span>
    );
}
