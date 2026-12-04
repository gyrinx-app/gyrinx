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

export function Tabs({
    label,
    tabs,
    value,
    onChange,
    size = "md",
    variant = "default",
    fill = false,
    mobile,
}: {
    label: string;
    tabs: readonly PanelTab[];
    value: string;
    onChange: (value: string) => void;
    size?: keyof (typeof recipe.variants)["default"]["button"];
    variant?: keyof typeof recipe.variants;
    fill?: boolean;
    mobile?: {
        visibleLimit: number;
        heading: string;
        menuLabel: string;
        placeholder: string;
    };
}) {
    const style = recipe.variants[variant];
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
    if (!selected) return null;
    const overflow = mobile && tabs.length > mobile.visibleLimit;
    const buttonStyle =
        mobile && variant === "default"
            ? `${recipe.compactButton[size]} sm:px-3`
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
        if (tabs[next].id === selected.id) {
            buttons.current[next]?.focus();
            return;
        }
        requestedFocus.current = next;
        onChange(tabs[next].id);
    }

    return (
        <>
            <div className={style.list}>
                <div className="contents" role="tablist" aria-label={label}>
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
                            className={`${buttonStyle} ${tab === selected ? style.active : style.inactive} ${fill ? "flex-1" : ""} ${overflow && tab !== selected ? "hidden sm:inline-flex" : ""}`}
                            onClick={() => onChange(tab.id)}
                            onKeyDown={(event) => move(event, index)}
                        >
                            {tab.icon && (
                                <span aria-hidden="true" className={style.icon}>
                                    {tab.icon}
                                </span>
                            )}
                            {tab.label}
                            {tab.suffix}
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
                {variant === "default" && (
                    <span aria-hidden="true" className={recipe.end} />
                )}
            </div>
            {tabs.map((tab, index) => (
                <div
                    key={tab.id}
                    role="tabpanel"
                    id={`${id}-panel-${index}`}
                    aria-labelledby={`${id}-tab-${index}`}
                    className={`${recipe.panel} focus-ring`}
                    tabIndex={0}
                    hidden={tab !== selected}
                >
                    {tab.content}
                </div>
            ))}
        </>
    );
}
