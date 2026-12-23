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
    actions,
}: {
    label: string;
    tabs: readonly PanelTab[];
    value: string;
    onChange: (value: string) => void;
    size?: keyof (typeof recipe.variants)["default"]["button"];
    variant?: keyof typeof recipe.variants | "catalogue" | "inset";
    /** Adjacent links and menus stay outside the tablist and its arrow-key cycle. */
    actions?: ReactNode;
    fill?: boolean;
    wrapStrip?: (strip: ReactNode) => ReactNode;
    mobile?: {
        visibleLimit: number;
        heading: string;
        menuLabel: string;
        placeholder: string;
    };
}) {
    const counted = variant === "catalogue";
    const inset = variant === "inset";
    const style = recipe.variants[counted || inset ? "default" : variant];
    const active = counted ? catalogue.tabActive : style.active;
    const inactive = counted ? catalogue.tabInactive : style.inactive;
    const id = useId();
    const buttons = useRef<Array<HTMLButtonElement | null>>([]);
    const requestedFocus = useRef<number | null>(null);
    useLayoutEffect(() => {
        if (requestedFocus.current !== null) {
            buttons.current[requestedFocus.current]?.focus();
            requestedFocus.current = null;
        }
    }, [value]);
    const selected = tabs.find((tab) => tab.id === value) ?? tabs[0];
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
        requestedFocus.current = next;
        onChange(tabs[next].id);
    }

    const strip = selected ? (
        <div
            className={
                inset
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
                            inset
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
            {!inset && variant !== "segmented" && (
                <span aria-hidden="true" className={recipe.end} />
            )}
            {actions && <div className="n26-tab-actions">{actions}</div>}
        </div>
    ) : null;
    return (
        <>
            {wrapStrip ? wrapStrip(strip) : strip}
            {tabs.map((tab, index) => (
                <div
                    key={tab.id}
                    role="tabpanel"
                    id={`${id}-panel-${index}`}
                    aria-label={counted ? tab.label : undefined}
                    aria-labelledby={counted ? undefined : `${id}-tab-${index}`}
                    className={
                        counted ? "focus-ring" : `${recipe.panel} focus-ring`
                    }
                    tabIndex={0}
                    hidden={tab !== selected}
                >
                    {tab.content}
                </div>
            ))}
        </>
    );
}
