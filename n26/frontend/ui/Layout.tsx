import { createElement, type ComponentProps } from "react";

import cotton from "../generated/cotton.json";

type LayoutProps = Omit<ComponentProps<"div">, "className" | "style">;

const stackRecipe = {
    tight: "tight-stack",
    compact: "compact-stack",
    standard: "stack",
    roomy: "roomy-stack",
    generous: "generous-stack",
    spacious: "spacious-stack",
    page: "page-stack",
} as const;

type StackElement = "div" | "section" | "form" | "fieldset" | "ul" | "dl";
type StackElementProps = {
    [Element in StackElement]: { as: Element } & Omit<
        ComponentProps<Element>,
        "className" | "style"
    >;
}[StackElement];

export function Stack({
    as = "div",
    spacing = "standard",
    ...props
}: (StackElementProps | (LayoutProps & { as?: "div" })) & {
    spacing?: keyof typeof stackRecipe;
}) {
    return createElement(as, {
        ...props,
        className: cotton.layout[stackRecipe[spacing]],
    });
}

export function InlineGroup({
    variant = "default",
    ...props
}: LayoutProps & { variant?: "default" | "stretch" | "roomy" }) {
    const recipe = {
        default: cotton.layout.inline,
        stretch: cotton.layout["inline-stretch"],
        roomy: cotton.layout["inline-roomy"],
    }[variant];
    return <div {...props} className={recipe} />;
}

/** Join short, related controls. Put any overflow menu last. */
export function ButtonGroup(props: LayoutProps) {
    return <div {...props} role="group" className={cotton.buttonGroup} />;
}

/** Keep secondary links together. The group supplies the separators. */
export function ActionLinks(props: LayoutProps) {
    return <div {...props} className={cotton.actionLinks} />;
}

export function SplitRow(props: LayoutProps) {
    return <div {...props} className={cotton.layout.split} />;
}

type DividedListElement = "ul" | "ol" | "div";
type DividedListProps = {
    [Element in DividedListElement]: { as?: Element } & Omit<
        ComponentProps<Element>,
        "className" | "style"
    >;
}[DividedListElement];

type DividedListItemElement = "li" | "div" | "section";
type DividedListItemProps = {
    [Element in DividedListItemElement]: { as?: Element } & Omit<
        ComponentProps<Element>,
        "className" | "style"
    >;
}[DividedListItemElement];

/** Separate stacked rows with a rule. Put each row in a DividedListItem. */
export function DividedList({ as = "ul", role, ...props }: DividedListProps) {
    return createElement(as, {
        ...props,
        role: role ?? (as === "div" ? undefined : "list"),
        className: "divide-y divide-box-border",
    });
}

/** One row in a DividedList. The list owns the divider and the row padding. */
export function DividedListItem({ as = "li", ...props }: DividedListItemProps) {
    return createElement(as, {
        ...props,
        className: "py-3 first:pt-0 last:pb-0",
    });
}
