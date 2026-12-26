import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { inks, type Texture } from "./engine";

export type Size = { width: number; height: number };

/** Follow an element's size, starting from one supplied for the server. */
export function useSize(initialSize?: Size) {
    const holder = useRef<HTMLSpanElement>(null);
    const [measured, setMeasured] = useState<Size>();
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
        if (typeof ResizeObserver === "undefined") return;
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        return () => observer.disconnect();
    }, []);
    const { width, height } = measured ??
        initialSize ?? { width: 0, height: 0 };
    return { holder, width, height };
}

export function InkPaths({ texture }: { texture: Texture }) {
    return inks.map(
        (ink) =>
            texture.paths[ink] && (
                <path key={ink} data-ink={ink} d={texture.paths[ink]} />
            ),
    );
}

/** One SVG unit is one texture pixel. */
export function PixelSvg({
    texture,
    children = <InkPaths texture={texture} />,
}: {
    texture: Texture;
    children?: ReactNode;
}) {
    const { margin, pixel } = texture;
    const columns = texture.columns + margin * 2,
        rows = texture.rows + margin * 2;
    return (
        <svg
            width={columns * pixel}
            height={rows * pixel}
            viewBox={`${-margin} ${-margin} ${columns} ${rows}`}
            style={{ margin: -margin * pixel }}
            shapeRendering="crispEdges"
            focusable="false"
        >
            {children}
        </svg>
    );
}
