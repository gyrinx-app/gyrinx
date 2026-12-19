import type { ComponentProps } from "react";
import cotton from "../generated/cotton.json";
import { useBusyControl } from "./Busy";

export type ButtonLinkSize = keyof typeof cotton.buttons.sizes;
export type ButtonLinkVariant = keyof typeof cotton.buttons.link.plain;

type ButtonAppearance = {
    size?: ButtonLinkSize | "default";
    variant?: ButtonLinkVariant | "danger-outlined";
    outlined?: boolean;
    compact?: boolean;
};

// Menus and disclosure controls use the same appearance on their own triggers.
export function buttonClasses({
    variant = "default",
    size = "md",
    compact = false,
    outlined = false,
    link = false,
}: ButtonAppearance & { link?: boolean } = {}) {
    const recipe = cotton.buttons;
    const kind = link ? recipe.link : recipe.button;
    const styles =
        outlined || variant === "danger-outlined" ? kind.outlined : kind.plain;
    const tone = variant === "danger-outlined" ? "danger" : variant;
    // Text actions already remove all horizontal padding.
    const widths =
        compact && tone !== "text" && tone !== "text-danger"
            ? recipe.compact
            : recipe.sizes;
    return `${styles[tone]} ${widths[size === "default" ? "md" : size]}`;
}

/** Perform an action. Omit size for medium. Use type="submit" to submit a form. */
export function Button({
    busy = false,
    variant,
    size,
    compact,
    outlined,
    className = "",
    type = "button",
    ...props
}: ComponentProps<"button"> & ButtonAppearance & { busy?: boolean }) {
    const busyProps = useBusyControl(busy);
    const styles = buttonClasses({ variant, size, compact, outlined });
    return (
        <button
            {...props}
            {...busyProps}
            type={type}
            className={`${styles} ${className}`}
        />
    );
}

/** Navigate with a link that matches a neighbouring action button. */
export function ButtonLink({
    busy = false,
    variant,
    size,
    compact,
    outlined,
    className = "",
    ...props
}: ComponentProps<"a"> & {
    href: string;
    variant?: ButtonLinkVariant;
    size?: ButtonLinkSize;
    compact?: boolean;
    outlined?: boolean;
    busy?: boolean;
}) {
    const busyProps = useBusyControl(busy);
    const styles = buttonClasses({
        variant,
        size,
        compact,
        outlined,
        link: true,
    });
    return <a {...props} {...busyProps} className={`${styles} ${className}`} />;
}
