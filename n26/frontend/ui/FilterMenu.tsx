import { createElement, useEffect, useId, useRef, useState } from "react";
import cotton from "../generated/cotton.json";
import { useAnchoredPlacement, useDismiss } from "./anchoredPanel";
import { Button, FormActions } from "./index";

export type FilterOption = {
    value: string;
    label: string;
};

export type FilterMenuSize = "md" | "sm" | "xs";

function openingValues(
    options: FilterOption[],
    selected: string[] | undefined,
    selectAll: boolean,
) {
    if (selected && selected.length > 0) return selected.slice();
    return selectAll ? options.map((option) => option.value) : [];
}

function ChevronDown() {
    return (
        <svg
            className="size-4"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
        >
            {cotton.icons["chevron-down"].map(({ tag, attrs }, key) =>
                createElement(tag, { ...attrs, key }),
            )}
        </svg>
    );
}

/** Link-style commands for changing an in-page selection. */
export function SelectionLinks({
    onAll,
    onNone,
    className = "text-sm",
}: {
    onAll: () => void;
    onNone: () => void;
    className?: string;
}) {
    return (
        <div className={`inline-flex items-center ${className}`}>
            <button
                type="button"
                className={cotton.filterMenu.quickAction}
                onClick={onAll}
            >
                All
            </button>
            <span aria-hidden="true" className={cotton.filterMenu.separator}>
                /
            </span>
            <button
                type="button"
                className={cotton.filterMenu.quickAction}
                onClick={onNone}
            >
                None
            </button>
        </div>
    );
}

export function FilterMenu({
    label,
    options,
    onApply,
    name,
    selected,
    selectAll = true,
    applyLabel = "Apply filters",
    cancelLabel = "Cancel",
    size = "sm",
    align = "start",
    width = 320,
}: {
    label: string;
    options: FilterOption[];
    onApply: (values: string[]) => void;
    /** When set, ticked values post under this name and a matching filter-reset restores every option. */
    name?: string;
    selected?: string[];
    selectAll?: boolean;
    applyLabel?: string;
    cancelLabel?: string;
    size?: FilterMenuSize;
    align?: "start" | "end";
    width?: number;
}) {
    const panelId = useId();
    const root = useRef<HTMLDivElement>(null);
    const trigger = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const snapshot = useRef<string[]>([]);
    const [open, setOpen] = useState(false);
    const [values, setValues] = useState(() =>
        openingValues(options, selected, selectAll),
    );
    // A draft count would shift nearby controls when a pointer dismisses the menu.
    const [appliedCount, setAppliedCount] = useState(values.length);

    useEffect(() => {
        if (name === undefined) return;
        function onReset(event: Event) {
            const detail = (event as CustomEvent<{ name?: string }>).detail;
            if (!detail || detail.name !== name) return;
            setValues(options.map((option) => option.value));
            setAppliedCount(options.length);
        }
        window.addEventListener("filter-reset", onReset);
        return () => window.removeEventListener("filter-reset", onReset);
    }, [name, options]);

    useDismiss(root, trigger, open, () => setOpen(false));
    const panelStyle = useAnchoredPlacement({
        open,
        trigger,
        panel,
        align,
        width,
        gap: 4,
        clampHeight: true,
    });

    function show() {
        snapshot.current = values.slice();
        setOpen(true);
    }

    function closeAndFocus() {
        setOpen(false);
        trigger.current?.focus();
    }

    function select(value: string, selected: boolean) {
        setValues((previous) => {
            if (selected) {
                return options
                    .map((option) => option.value)
                    .filter(
                        (candidate) =>
                            candidate === value || previous.includes(candidate),
                    );
            }
            return previous.filter((candidate) => candidate !== value);
        });
    }

    return (
        <div ref={root} className={cotton.filterMenu.root}>
            {name
                ? values.map((value) => (
                      <input
                          key={value}
                          type="hidden"
                          name={name}
                          value={value}
                      />
                  ))
                : null}
            <button
                ref={trigger}
                type="button"
                className={
                    size === "xs"
                        ? cotton.filterMenu.triggerXs
                        : size === "md"
                          ? cotton.filterMenu.triggerMd
                          : cotton.filterMenu.trigger
                }
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => (open ? setOpen(false) : show())}
            >
                <span className={cotton.filterMenu.triggerContent}>
                    {label}
                    {appliedCount !== options.length && (
                        <span className={cotton.filterMenu.count}>
                            {appliedCount}
                        </span>
                    )}
                    <ChevronDown />
                </span>
            </button>
            {open && (
                <div
                    ref={panel}
                    id={panelId}
                    role="group"
                    aria-label={`Filter: ${label}`}
                    className={`${cotton.filterMenu.panel} fixed flex flex-col`}
                    style={panelStyle}
                >
                    {/* Shrink the choices before moving Apply below the visible panel. */}
                    <div
                        className={`${cotton.filterMenu.body} flex min-h-0 flex-col [@media(height<24rem)]:py-2`}
                    >
                        <SelectionLinks
                            className={cotton.filterMenu.quickActions}
                            onAll={() =>
                                setValues(options.map((option) => option.value))
                            }
                            onNone={() => setValues([])}
                        />
                        <div
                            className={`${cotton.filterMenu.options} relative min-h-8`}
                        >
                            {options.map((option) => (
                                <div
                                    key={option.value}
                                    className={cotton.filterMenu.option}
                                >
                                    <label
                                        role="checkbox"
                                        aria-checked={values.includes(
                                            option.value,
                                        )}
                                        tabIndex={0}
                                        className={`${cotton.filterMenu.checkbox} min-w-0 flex-1`}
                                        onClick={(event) => {
                                            event.preventDefault();
                                            select(
                                                option.value,
                                                !values.includes(option.value),
                                            );
                                        }}
                                        onKeyDown={(event) => {
                                            if (
                                                event.key !== "Enter" &&
                                                event.key !== " "
                                            )
                                                return;
                                            event.preventDefault();
                                            select(
                                                option.value,
                                                !values.includes(option.value),
                                            );
                                        }}
                                    >
                                        <input
                                            type="checkbox"
                                            tabIndex={-1}
                                            aria-hidden="true"
                                            className={
                                                cotton.filterMenu.checkboxInput
                                            }
                                            checked={values.includes(
                                                option.value,
                                            )}
                                            disabled
                                            readOnly
                                        />
                                        <span
                                            aria-hidden="true"
                                            className={
                                                cotton.filterMenu
                                                    .checkboxIndicatorWrap
                                            }
                                        >
                                            <span
                                                className={`${cotton.filterMenu.checkboxIndicator} ${
                                                    values.includes(
                                                        option.value,
                                                    )
                                                        ? cotton.filterMenu
                                                              .checkboxIndicatorChecked
                                                        : cotton.filterMenu
                                                              .checkboxIndicatorUnchecked
                                                }`}
                                            >
                                                <svg
                                                    className={`${cotton.filterMenu.checkboxCheck} ${
                                                        values.includes(
                                                            option.value,
                                                        )
                                                            ? cotton.filterMenu
                                                                  .checkboxCheckChecked
                                                            : cotton.filterMenu
                                                                  .checkboxCheckUnchecked
                                                    }`}
                                                    fill="none"
                                                    viewBox="0 0 24 24"
                                                    stroke="currentColor"
                                                    strokeWidth="3"
                                                >
                                                    <path
                                                        strokeLinecap="round"
                                                        strokeLinejoin="round"
                                                        d="M5 13l4 4L19 7"
                                                    />
                                                </svg>
                                            </span>
                                        </span>
                                        <span
                                            className={
                                                cotton.filterMenu
                                                    .checkboxContent
                                            }
                                        >
                                            <span
                                                className={
                                                    cotton.filterMenu
                                                        .checkboxText
                                                }
                                            >
                                                {option.label}
                                            </span>
                                        </span>
                                    </label>
                                    <span
                                        className={cotton.filterMenu.separator}
                                    >
                                        ·
                                    </span>
                                    <button
                                        type="button"
                                        className={cotton.filterMenu.only}
                                        aria-label={`Select only: ${option.label}`}
                                        onClick={() =>
                                            setValues([option.value])
                                        }
                                    >
                                        only
                                    </button>
                                </div>
                            ))}
                        </div>
                        <FormActions
                            className={`${cotton.filterMenu.actions} [@media(height<24rem)]:mt-1 [@media(height<24rem)]:pt-1`}
                        >
                            <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => {
                                    setValues(snapshot.current);
                                    closeAndFocus();
                                }}
                            >
                                {cancelLabel}
                            </Button>
                            <Button
                                size="sm"
                                variant="primary"
                                onClick={() => {
                                    setAppliedCount(values.length);
                                    onApply(values);
                                    closeAndFocus();
                                }}
                            >
                                {applyLabel}
                            </Button>
                        </FormActions>
                    </div>
                </div>
            )}
        </div>
    );
}
