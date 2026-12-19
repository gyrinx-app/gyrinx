import { useState, type ReactNode } from "react";

/** Stand in for a GET response so applying or clearing a filter stays in this preview. */
export function FilterPreview({
    initial = "",
    children,
}: {
    initial?: string;
    children: (applied: URLSearchParams) => ReactNode;
}) {
    const [applied, setApplied] = useState(() => new URLSearchParams(initial));
    return (
        <div
            key={applied.toString()}
            onSubmit={(event) => {
                event.preventDefault();
                if (!(event.target instanceof HTMLFormElement)) return;
                const query = new URLSearchParams();
                for (const [name, value] of new FormData(event.target)) {
                    if (typeof value === "string") query.set(name, value);
                }
                setApplied(query);
            }}
            onClick={(event) => {
                if (
                    event.button === 0 &&
                    !event.ctrlKey &&
                    !event.metaKey &&
                    !event.shiftKey &&
                    !event.altKey &&
                    event.target instanceof Element &&
                    event.target.closest('a[href="."]')
                ) {
                    event.preventDefault();
                    setApplied(new URLSearchParams());
                }
            }}
        >
            {children(applied)}
        </div>
    );
}
