import {
    createContext,
    useContext,
    type ComponentProps,
    type MouseEvent,
    type MouseEventHandler,
    type ReactNode,
} from "react";
import { Button, ButtonLink, Icon } from "./index";
import cotton from "../generated/cotton.json";

export type CardChoiceControl = {
    key: string;
    label: string;
    href: string;
    dismissHref: string;
    restoreHref: string;
    back: string;
    resolved: boolean;
    full: boolean;
    several: boolean;
    followsStatus: boolean;
};

export type CardControls = {
    csrfToken: string;
    frozen: boolean;
    countersFrozen?: boolean;
    pendingTally?: string;
    pendingChoice?: string;
    onTally?: (
        assignment: string,
        change: number,
        name: string,
        href: string,
    ) => void;
    onChoiceVisibility?: (choice: CardChoiceControl) => void;
};
export const CardControlsContext = createContext<CardControls | null>(null);

/** The same control can submit a settings form or update an individual card. */
export function ChoiceVisibilityButton({
    label,
    action,
    size = "xs",
    ...props
}: Omit<
    ComponentProps<typeof Button>,
    "variant" | "children" | "className" | "size"
> & {
    label: string;
    action: "Dismiss" | "Restore" | "Retry restore" | "Review choices";
    size?: "xs" | "sm";
}) {
    return (
        <Button
            {...props}
            size={size}
            variant="subtle"
            className={
                size === "xs" ? "n26-inline-choice shrink-0" : "shrink-0"
            }
            aria-label={`${action} ${label}`}
        >
            {action === "Dismiss" ? (
                <span className="n26-icon-only">
                    <Icon name="x" className="size-3" />
                </span>
            ) : (
                action
            )}
        </Button>
    );
}

export type CardChoiceProps = {
    choice?: CardChoiceControl;
    value?: string | null;
    /** Supply the card's own prompt for actions such as Add or Choose tier. */
    prompt?: string;
    dismissed?: boolean;
    /** For a value edited with a separate pencil, supply its accessible name. */
    editLabel?: string;
    onClick?: MouseEventHandler<HTMLAnchorElement>;
    busy?: boolean;
    size?: "xs" | "md" | "lg";
};

/** A choice on a card. Only a choice with a picker URL can be edited. */
export function CardChoice({
    choice,
    value,
    prompt,
    dismissed = false,
    editLabel,
    onClick,
    busy,
    size = "xs",
}: CardChoiceProps) {
    const controls = useContext(CardControlsContext);
    const href = !dismissed && choice?.href;
    const visibilityHref = choice?.restoreHref || choice?.dismissHref;
    const dismiss = choice &&
        visibilityHref &&
        controls?.onChoiceVisibility && (
            <ChoiceVisibilityButton
                action={choice.restoreHref ? "Restore" : "Dismiss"}
                label={choice.label}
                data-busy="off"
                onClick={() => controls.onChoiceVisibility?.(choice)}
                disabled={controls.frozen}
                busy={controls.pendingChoice === visibilityHref}
            />
        );
    const display = dismissed ? "Dismissed" : value || "—";
    const picker = {
        busy,
        "aria-disabled": controls?.frozen || undefined,
        "data-busy": onClick ? "off" : undefined,
        onClick: controls?.frozen
            ? (event: MouseEvent<HTMLAnchorElement>) => event.preventDefault()
            : onClick,
    };
    if (editLabel)
        return (
            <span className="inline-flex min-w-0 max-w-full items-center gap-1 align-baseline">
                <span className="min-w-0 break-words text-right">
                    {display}
                </span>
                {dismiss}
                {href && (
                    <ButtonLink
                        {...picker}
                        href={href}
                        size="xs"
                        variant="subtle"
                        className="n26-edit-link"
                        aria-label={editLabel}
                    >
                        <Icon name="pencil" className="" />
                    </ButtonLink>
                )}
            </span>
        );

    function link(label: ReactNode) {
        return href ? (
            <ButtonLink
                {...picker}
                href={href}
                size={size}
                variant="subtle"
                className={
                    size === "xs"
                        ? "n26-inline-choice text-left"
                        : "max-w-full whitespace-normal! text-left"
                }
            >
                {label}
            </ButtonLink>
        ) : (
            <span className="min-w-0 wrap-anywhere">{label}</span>
        );
    }
    const action =
        prompt ??
        (href && !choice.resolved
            ? choice.followsStatus
                ? "Resolve"
                : "Choose"
            : "");
    const held = prompt === undefined ? !action && display : value;
    return (
        <span className="min-w-0 max-w-full">
            {held && link(held)}
            {held && (action || dismiss) && " "}
            {action && href ? (
                <span className="n26-choice-actions" role="group">
                    {link(
                        <>
                            {action}
                            {choice.followsStatus && action === "Resolve" && (
                                <Icon
                                    name="arrow-right"
                                    className="size-3.5 shrink-0"
                                />
                            )}
                        </>,
                    )}
                    {dismiss}
                </span>
            ) : (
                <>
                    {action && (
                        <span className={cotton.modelPreview.prompt}>
                            {action}
                        </span>
                    )}
                    {dismiss}
                </>
            )}
        </span>
    );
}
