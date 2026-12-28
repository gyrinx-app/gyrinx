import {
    createContext,
    useContext,
    useEffect,
    useId,
    useRef,
    useState,
    type KeyboardEvent,
    type ReactNode,
} from "react";
import { Icon } from "./index";
import cotton from "../generated/cotton.json";
import { buttonClasses } from "./Button";
import { isVirtualClick } from "./ActionMenu";
import { useDismiss, useMenuPlacement } from "./anchoredPanel";

// Include links, submit buttons and radio options in keyboard navigation.
const ITEMS =
    '[role="menuitem"], [role="menuitemradio"], [role="menuitemcheckbox"]';

type Edge = "first" | "last";

// Allow nested entries to dismiss their containing menu.
const CloseMenu = createContext<() => void>(() => {});

/**
 * A WAI-ARIA menu button supporting links, form submissions and radio options.
 * Arrow keys, Home and End navigate; Escape restores trigger focus, and Tab
 * continues from it.
 */
export function MenuButton({
    label,
    title,
    size = "default",
    variant = "default",
    disabled = false,
    compact = variant === "ghost",
    compactItems = false,
    className = buttonClasses({ size, variant, compact }),
    trigger,
    align = "end",
    minWidth = "12rem",
    children,
}: {
    /** The button's accessible name. */
    label: string;
    title?: string;
    size?: "default" | "sm";
    variant?: "default" | "ghost";
    disabled?: boolean;
    compact?: boolean;
    /** Fit longer action lists on desktop while retaining full touch targets. */
    compactItems?: boolean;
    className?: string;
    /** What the button shows. */
    trigger: ReactNode;
    align?: "start" | "end";
    /** A CSS length. */
    minWidth?: string;
    children: ReactNode;
}) {
    const triggerId = useId();
    const panelId = useId();
    const root = useRef<HTMLDivElement>(null);
    const button = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const pendingFocus = useRef<Edge | null>(null);
    const [open, setOpen] = useState(false);

    useDismiss(root, button, open, () => setOpen(false));
    const placement = useMenuPlacement({
        open,
        trigger: button,
        panel,
        align,
        minWidth,
    });

    function items() {
        return [
            ...(panel.current?.querySelectorAll<HTMLElement>(ITEMS) ?? []),
        ].filter((item) => item.checkVisibility?.() ?? true);
    }

    function focusEdge(edge: Edge) {
        const list = items();
        const target = edge === "first" ? list[0] : list.at(-1);
        target?.focus({ preventScroll: true });
        target?.scrollIntoView?.({ block: "nearest" });
    }

    useEffect(() => {
        if (open && pendingFocus.current) focusEdge(pendingFocus.current);
        pendingFocus.current = null;
    }, [open]);

    // Keep submitting forms mounted until navigation. Close the restored
    // menu on back/forward cache return.
    useEffect(() => {
        function onPageShow(event: PageTransitionEvent) {
            if (event.persisted) setOpen(false);
        }
        window.addEventListener("pageshow", onPageShow);
        return () => window.removeEventListener("pageshow", onPageShow);
    }, []);

    function openAt(edge: Edge) {
        if (open) {
            focusEdge(edge);
            return;
        }
        pendingFocus.current = edge;
        setOpen(true);
    }

    function onTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
        if (
            event.key === "Enter" ||
            event.key === " " ||
            event.key === "ArrowDown"
        ) {
            event.preventDefault();
            openAt("first");
        } else if (event.key === "ArrowUp") {
            event.preventDefault();
            openAt("last");
        }
    }

    function onPanelKeyDown(event: KeyboardEvent<HTMLDivElement>) {
        const list = items();
        const at = list.indexOf(document.activeElement as HTMLElement);
        switch (event.key) {
            case "ArrowDown":
                event.preventDefault();
                list[at < 0 ? 0 : (at + 1) % list.length]?.focus();
                break;
            case "ArrowUp":
                event.preventDefault();
                list[
                    at < 0
                        ? list.length - 1
                        : (at - 1 + list.length) % list.length
                ]?.focus();
                break;
            case "Home":
                event.preventDefault();
                list[0]?.focus();
                break;
            case "End":
                event.preventDefault();
                list.at(-1)?.focus();
                break;
            case " ":
                if (at >= 0) {
                    event.preventDefault();
                    list[at].click();
                }
                break;
            case "Tab":
                // Restore trigger focus before unmounting so Tab continues
                // from it in document order.
                button.current?.focus();
                setOpen(false);
                break;
        }
    }

    return (
        <div ref={root} className="relative inline-block">
            <button
                ref={button}
                disabled={disabled}
                type="button"
                className={className}
                id={triggerId}
                aria-label={label}
                title={title}
                aria-haspopup="menu"
                aria-expanded={open}
                aria-controls={open ? panelId : undefined}
                onClick={(event) => {
                    if (open) {
                        if (panel.current?.contains(document.activeElement))
                            button.current?.focus();
                        setOpen(false);
                        return;
                    }
                    if (isVirtualClick(event.nativeEvent))
                        pendingFocus.current = "first";
                    setOpen(true);
                }}
                onKeyDown={onTriggerKeyDown}
                onKeyUp={(event) => {
                    if (event.key === " ") event.preventDefault();
                }}
            >
                {trigger}
            </button>
            {open && (
                <div
                    ref={panel}
                    id={panelId}
                    role="menu"
                    aria-orientation="vertical"
                    aria-labelledby={triggerId}
                    className={`${cotton.actionMenu.panel} fixed ${compactItems ? "pointer-fine:[&>[role=menuitem]]:py-1" : ""}`}
                    style={placement}
                    onKeyDown={onPanelKeyDown}
                    onPointerMove={(event) => {
                        const item = (
                            event.target as HTMLElement
                        ).closest<HTMLElement>(ITEMS);
                        item?.focus({ preventScroll: true });
                    }}
                >
                    <CloseMenu.Provider
                        value={() => {
                            button.current?.focus({ preventScroll: true });
                            setOpen(false);
                        }}
                    >
                        {children}
                    </CloseMenu.Provider>
                </div>
            )}
        </div>
    );
}

const itemClass = (tone: "default" | "danger") =>
    tone === "danger" ? cotton.actionMenu.itemDanger : cotton.actionMenu.item;

/** A link entry that closes the menu on activation. */
export function MenuLink({
    href,
    newTab = false,
    tone = "default",
    children,
}: {
    href: string;
    newTab?: boolean;
    tone?: "default" | "danger";
    children: ReactNode;
}) {
    const close = useContext(CloseMenu);
    return (
        <a
            role="menuitem"
            tabIndex={-1}
            href={href}
            target={newTab ? "_blank" : undefined}
            rel={newTab ? "noopener" : undefined}
            className={itemClass(tone)}
            onClick={close}
        >
            <span className={cotton.actionMenu.itemLabel}>{children}</span>
        </a>
    );
}

/**
 * A submit entry whose form wrapper is excluded from the accessible menu
 * structure.
 */
export function MenuSubmit({
    action,
    fields,
    tone = "default",
    children,
}: {
    action: string;
    /** Hidden inputs, in order, as name and value. */
    fields: [string, string][];
    tone?: "default" | "danger";
    children: ReactNode;
}) {
    return (
        <form method="post" action={action} role="none">
            {fields.map(([name, value]) => (
                <input key={name} type="hidden" name={name} value={value} />
            ))}
            <button
                type="submit"
                role="menuitem"
                tabIndex={-1}
                className={`${itemClass(tone)} w-full`}
            >
                <span className={cotton.actionMenu.itemLabel}>{children}</span>
            </button>
        </form>
    );
}

export function MenuSeparator() {
    return (
        <div
            role="separator"
            aria-orientation="horizontal"
            className={cotton.actionMenu.separator}
        />
    );
}

/** A named group of menu entries, equivalent to c-ui.dropdown.group. */
export function MenuGroup({
    label,
    children,
}: {
    label: string;
    children: ReactNode;
}) {
    const labelId = useId();
    return (
        <div
            role="group"
            aria-labelledby={labelId}
            className={cotton.dropdownGroup.root}
        >
            <div id={labelId} className={cotton.dropdownGroup.label}>
                {label}
            </div>
            {children}
        </div>
    );
}

/** A transient menu action, styled by the same Cotton recipe as menu links. */
export function MenuAction({
    checked,
    checkType = "radio",
    children,
    onClick,
    disabled = false,
    tone = "default",
}: {
    children: ReactNode;
    onClick: () => void;
    checked?: boolean;
    checkType?: "checkbox" | "radio";
    disabled?: boolean;
    tone?: "default" | "danger";
}) {
    const close = useContext(CloseMenu);
    return (
        <button
            type="button"
            role={
                checked === undefined
                    ? "menuitem"
                    : checkType === "checkbox"
                      ? "menuitemcheckbox"
                      : "menuitemradio"
            }
            aria-checked={checked}
            tabIndex={-1}
            aria-disabled={disabled || undefined}
            className={`${itemClass(tone)} w-full text-left ${disabled ? "cursor-not-allowed opacity-40 hover:bg-transparent!" : ""}`}
            onClick={() => {
                if (!disabled) {
                    close();
                    onClick();
                }
            }}
        >
            <span
                className={`${cotton.actionMenu.itemLabel} inline-flex items-center gap-2`}
            >
                {checked !== undefined && (
                    <Icon
                        name="check"
                        className={checked ? "size-4" : "invisible size-4"}
                    />
                )}
                {children}
            </span>
        </button>
    );
}
