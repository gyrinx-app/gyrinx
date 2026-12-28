import {
    useId,
    useLayoutEffect,
    useRef,
    type KeyboardEvent,
    type ReactNode,
} from "react";
import cotton from "../generated/cotton.json";
import { QuickSwitcher } from "./QuickSwitcher";

export type PanelTab = {
    id: string;
    label: string;
    content: ReactNode;
    icon?: ReactNode;
    suffix?: ReactNode;
};

const recipe = cotton.panelTabs;
const catalogue = cotton.hireCatalogue;

export function Tabs({
    label,
    tabs,
    value,
    onChange,
    size = "md",
    variant = "default",
    fill = false,
    mobile,
    wrapStrip,
    wrapPanels,
    actions,
}: {
    label: string;
    tabs: readonly PanelTab[];
    /** Use null to display all the panels together without a tab strip. */
    value: string | null;
    onChange: (value: string) => void;
    size?: keyof (typeof recipe.variants)["default"]["button"];
    variant?: keyof typeof recipe.variants | "catalogue" | "inset" | "sections";
    /** Adjacent links and menus stay outside the tablist and its arrow-key cycle. */
    actions?: ReactNode;
    fill?: boolean;
    wrapStrip?: (strip: ReactNode) => ReactNode;
    /** Keep the same panel layout across breakpoints to retain local state. */
    wrapPanels?: (panels: ReactNode[]) => ReactNode;
    mobile?: {
        visibleLimit: number;
        heading: string;
        menuLabel: string;
        placeholder: string;
    };
}) {
    const counted = variant === "catalogue";
    const inset = variant === "inset";
    const sections = variant === "sections";
    const style =
        recipe.variants[counted || inset || sections ? "default" : variant];
    const active = counted ? catalogue.tabActive : style.active;
    const inactive = counted ? catalogue.tabInactive : style.inactive;
    const id = useId();
    const buttons = useRef<Array<HTMLButtonElement | null>>([]);
    useLayoutEffect(() => {
        // Arrow keys and browser history can both move the selection.
        // Follow it only while focus is in this tab strip.
        const strip = buttons.current;
        if (strip.some((button) => button === document.activeElement))
            strip.find((button) => button?.tabIndex === 0)?.focus();
    }, [value]);
    const selected =
        value === null
            ? null
            : (tabs.find((tab) => tab.id === value) ?? tabs[0]);
    const overflow = mobile && tabs.length > mobile.visibleLimit;
    const buttonStyle = counted
        ? catalogue.tab
        : mobile && size === "md" && variant === "default"
          ? `${recipe.compactButton.md} sm:px-3`
          : style.button[size];

    function move(event: KeyboardEvent<HTMLButtonElement>, index: number) {
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey)
            return;

        let next: number;
        switch (event.key) {
            case "ArrowLeft":
                next = (index - 1 + tabs.length) % tabs.length;
                break;
            case "ArrowRight":
                next = (index + 1) % tabs.length;
                break;
            case "Home":
                next = 0;
                break;
            case "End":
                next = tabs.length - 1;
                break;
            default:
                return;
        }
        event.preventDefault();
        if (tabs[next].id === selected?.id) {
            buttons.current[next]?.focus();
            return;
        }
        onChange(tabs[next].id);
    }

    const strip = selected ? (
        <div
            className={
                sections
                    ? "n26-section-nav"
                    : inset
                      ? "n26-inset-tabs"
                      : counted
                        ? `relative ${style.list}`
                        : style.list
            }
        >
            <div
                className={inset ? "n26-inset-list" : "contents"}
                role="tablist"
                aria-label={label}
            >
                {tabs.map((tab, index) => (
                    <button
                        key={tab.id}
                        ref={(node) => {
                            buttons.current[index] = node;
                        }}
                        type="button"
                        role="tab"
                        id={`${id}-tab-${index}`}
                        aria-controls={`${id}-panel-${index}`}
                        aria-selected={tab === selected}
                        tabIndex={tab === selected ? 0 : -1}
                        className={
                            sections
                                ? "focus-ring"
                                : inset
                                  ? "n26-inset-tab focus-ring"
                                  : `${buttonStyle} ${tab === selected ? active : inactive} ${fill ? "flex-1" : ""} ${overflow && tab !== selected ? "hidden! sm:inline-flex!" : ""}`
                        }
                        onClick={() => onChange(tab.id)}
                        onKeyDown={(event) => move(event, index)}
                    >
                        {tab.icon && (
                            <span aria-hidden="true" className={style.icon}>
                                {tab.icon}
                            </span>
                        )}
                        <span>{tab.label}</span>
                        {tab.suffix && <> {tab.suffix}</>}
                    </button>
                ))}
            </div>
            {overflow && (
                <span className="order-last flex shrink-0 items-center border-b-2 border-box-border sm:hidden">
                    <QuickSwitcher
                        heading={mobile.heading}
                        menuLabel={mobile.menuLabel}
                        placeholder={mobile.placeholder}
                        align="end"
                        triggerWords={`+${tabs.length - 1} more`}
                        current={selected.id}
                        items={tabs.map(({ id, label }) => ({
                            label,
                            value: id,
                        }))}
                        onChoose={onChange}
                    />
                </span>
            )}
            {!inset && !sections && variant !== "segmented" && (
                <span aria-hidden="true" className={recipe.end} />
            )}
            {actions && <div className="n26-tab-actions">{actions}</div>}
        </div>
    ) : null;
    const panelClass =
        counted || sections ? "focus-ring" : `${recipe.panel} focus-ring`;
    const panels = tabs.map((tab, index) => (
        <div
            key={tab.id}
            role={selected ? "tabpanel" : undefined}
            id={selected ? `${id}-panel-${index}` : undefined}
            aria-label={selected && counted ? tab.label : undefined}
            aria-labelledby={
                selected && !counted ? `${id}-tab-${index}` : undefined
            }
            className={selected ? panelClass : undefined}
            tabIndex={selected ? 0 : undefined}
            hidden={!!selected && tab !== selected}
        >
            {tab.content}
        </div>
    ));
    return (
        <>
            {wrapStrip ? wrapStrip(strip) : strip}
            {wrapPanels ? wrapPanels(panels) : panels}
        </>
    );
}
