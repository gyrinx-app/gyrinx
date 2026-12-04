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
    level: 2 | 3 | 4 | 5 | 6;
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
        | "div"
        | "caption"
        | "dl"
        | "dt"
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
    children,
    variant = "supporting",
    ...props
}: TypographyProps & {
    variant?: keyof typeof text;
}) {
    return (
        <Text {...props} variant={variant} role="status">
            {children}
        </Text>
    );
}
