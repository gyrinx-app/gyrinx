import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import cotton from "../generated/cotton.json";

export type PanelTab = {
    id: string;
    label: string;
    content: ReactNode;
    icon?: ReactNode;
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
}: {
    label: string;
    tabs: readonly PanelTab[];
    value: string;
    onChange: (value: string) => void;
    size?: keyof (typeof recipe.variants)["default"]["button"];
    variant?: keyof typeof recipe.variants;
    fill?: boolean;
}) {
    const style = recipe.variants[variant];
    const id = useId();
    const buttons = useRef<Array<HTMLButtonElement | null>>([]);
    const selected = tabs.find((tab) => tab.id === value) ?? tabs[0];
    if (!selected) return null;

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
        onChange(tabs[next].id);
        buttons.current[next]?.focus();
    }

    return (
        <>
            <div className={style.list} role="tablist" aria-label={label}>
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
                        className={`${style.button[size]} ${tab === selected ? style.active : style.inactive} ${fill ? "flex-1" : ""}`}
                        onClick={() => onChange(tab.id)}
                        onKeyDown={(event) => move(event, index)}
                    >
                        {tab.icon && (
                            <span aria-hidden="true" className={style.icon}>
                                {tab.icon}
                            </span>
                        )}
                        {tab.label}
                    </button>
                ))}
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
