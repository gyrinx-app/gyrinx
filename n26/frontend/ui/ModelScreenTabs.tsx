import cotton from "../generated/cotton.json";
import { useBusyControl } from "./Busy";

export type ModelScreenTab = {
    label: string;
    href: string;
    current: boolean;
    busy?: boolean;
    onFollow?: (href: string) => void;
};

function ScreenLink({ tab }: { tab: ModelScreenTab }) {
    const progress = useBusyControl(tab.busy);
    return (
        <a
            href={tab.href}
            aria-current={tab.current ? "page" : undefined}
            className={
                cotton.modelCard.tab[String(tab.current) as "true" | "false"]
            }
            {...progress}
            onClick={(event) => {
                if (
                    !tab.onFollow ||
                    event.defaultPrevented ||
                    event.button !== 0 ||
                    event.altKey ||
                    event.ctrlKey ||
                    event.metaKey ||
                    event.shiftKey ||
                    event.currentTarget.target ||
                    event.currentTarget.hasAttribute("download")
                )
                    return;
                event.preventDefault();
                if (!tab.current) tab.onFollow(tab.href);
            }}
        >
            <span className="truncate">{tab.label}</span>
        </a>
    );
}

export function ModelScreenTabs({
    tabs,
    className = "mt-3",
}: {
    tabs: ModelScreenTab[];
    className?: string;
}) {
    return (
        <nav aria-label="This model's screens" className={className}>
            <div className={cotton.modelCard.tabStrip}>
                {tabs.map((tab) => (
                    <ScreenLink key={tab.href} tab={tab} />
                ))}
                <span aria-hidden="true" className={cotton.modelCard.tabEnd} />
            </div>
        </nav>
    );
}
