import type { HTMLAttributes, ReactNode } from "react";

import cotton from "../generated/cotton.json";

const { heading, text } = cotton.typography;

type TypographyProps = HTMLAttributes<HTMLElement> & {
    children: ReactNode;
    dateTime?: string;
    htmlFor?: string;
};

export function SectionHeading({
    level,
    variant = "section",
    className = "",
    children,
    ...props
}: TypographyProps & {
    level: 1 | 2 | 3 | 4 | 5 | 6;
    variant?: keyof typeof heading;
}) {
    const Heading = `h${level}` as const;
    return (
        <Heading
            {...props}
            className={`${heading[variant]} ${className}`.trim()}
        >
            {children}
        </Heading>
    );
}

export function Text({
    as: Element = "p",
    variant,
    className = "",
    children,
    ...props
}: TypographyProps & {
    as?:
        | "p"
        | "span"
        | "small"
        | "div"
        | "caption"
        | "dl"
        | "dt"
        | "dd"
        | "legend"
        | "output"
        | "summary"
        | "ul"
        | "ol"
        | "time"
        | "label";
    variant: keyof typeof text;
}) {
    return (
        <Element {...props} className={`${text[variant]} ${className}`.trim()}>
            {children}
        </Element>
    );
}

export function StatusText({
    as = "p",
    children,
    variant = "supporting",
    ...props
}: TypographyProps & {
    as?: "p" | "div" | "span";
    variant?: keyof typeof text;
}) {
    return (
        <Text {...props} as={as} variant={variant} role="status">
            {children}
        </Text>
    );
}

export function LiveRegion({
    className = "",
    variant,
    ...props
}: TypographyProps & { variant?: "small" }) {
    return (
        <div
            {...props}
            aria-live="polite"
            className={variant ? `${text[variant]} ${className}` : className}
        />
    );
}

export function InlineError({
    as = "p",
    className = "",
    ...props
}: TypographyProps & { as?: "p" | "div" }) {
    return (
        <Text
            {...props}
            as={as}
            variant="small"
            role="alert"
            className={`${text.error} ${className}`}
        />
    );
}
