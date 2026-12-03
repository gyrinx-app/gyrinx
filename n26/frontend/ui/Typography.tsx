import type { ReactNode } from "react";

const headingStyle = {
    section: "text-lg font-semibold",
    compact: "text-sm font-semibold text-ink-900 dark:text-ink-100",
};

export function SectionHeading({
    level,
    variant = "section",
    children,
}: {
    level: 2 | 3 | 4 | 5 | 6;
    variant?: keyof typeof headingStyle;
    children: ReactNode;
}) {
    const Heading = `h${level}` as const;
    return <Heading className={headingStyle[variant]}>{children}</Heading>;
}

const textStyle = {
    small: "text-sm",
    supporting: "text-sm text-muted",
};

export function Text({
    as: Element = "p",
    variant,
    children,
}: {
    as?: "p" | "span" | "div";
    variant: keyof typeof textStyle;
    children: ReactNode;
}) {
    return <Element className={textStyle[variant]}>{children}</Element>;
}
