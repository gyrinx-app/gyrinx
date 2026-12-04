import type { ReactNode } from "react";

import cotton from "../generated/cotton.json";

const { heading, text } = cotton.typography;

export function SectionHeading({
    level,
    variant = "section",
    className,
    children,
}: {
    level: 2 | 3 | 4 | 5 | 6;
    variant?: keyof typeof heading;
    className?: string;
    children: ReactNode;
}) {
    const Heading = `h${level}` as const;
    return (
        <Heading className={classes(heading[variant], className)}>
            {children}
        </Heading>
    );
}

export function Text({
    as: Element = "p",
    variant,
    className,
    ...props
}: {
    as?: "p" | "span" | "div" | "ul" | "ol" | "time" | "label";
    variant: keyof typeof text;
    children: ReactNode;
    className?: string;
    dateTime?: string;
    htmlFor?: string;
    id?: string;
    title?: string;
}) {
    return <Element {...props} className={classes(text[variant], className)} />;
}

export function StatusText({
    variant = "supporting",
    className,
    children,
}: {
    variant?: keyof typeof text;
    className?: string;
    children: ReactNode;
}) {
    return (
        <p role="status" className={classes(text[variant], className)}>
            {children}
        </p>
    );
}

function classes(recipe: string, layout?: string) {
    return layout ? `${recipe} ${layout}` : recipe;
}
