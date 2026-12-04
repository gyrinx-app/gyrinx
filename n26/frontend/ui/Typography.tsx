import type { ReactNode } from "react";

import cotton from "../generated/cotton.json";

const { heading, text } = cotton.typography;

export function SectionHeading({
    level,
    variant = "section",
    children,
}: {
    level: 2 | 3 | 4 | 5 | 6;
    variant?: keyof typeof heading;
    children: ReactNode;
}) {
    const Heading = `h${level}` as const;
    return <Heading className={heading[variant]}>{children}</Heading>;
}

export function Text({
    as: Element = "p",
    variant,
    children,
}: {
    as?: "p" | "span" | "div";
    variant: keyof typeof text;
    children: ReactNode;
}) {
    return <Element className={text[variant]}>{children}</Element>;
}

export function StatusText({ children }: { children: ReactNode }) {
    return (
        <p role="status" className={text.supporting}>
            {children}
        </p>
    );
}
