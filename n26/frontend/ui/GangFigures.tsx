import cotton from "../generated/cotton.json";
import { HelpPopover } from "./HelpPopover";
import { RosterBreakdown, type RosterSummaryData } from "./RosterBreakdown";

export type GangFiguresData = {
    items: Array<{
        short: string;
        label: string;
        value: string;
        absent: string;
        href: string;
    }>;
    roster: RosterSummaryData;
};

export function GangFigures({ data }: { data: GangFiguresData }) {
    const recipe = cotton.gangFigures;
    return (
        <div className={recipe.root}>
            <RosterBreakdown roster={data.roster} />
            <div className={`${recipe.wealth} min-w-0`}>
                <div className={recipe.scroll}>
                    <dl
                        className={recipe.list}
                        aria-label="Gang figures"
                        aria-live="polite"
                        aria-atomic="true"
                    >
                        {data.items.map((item, index) => (
                            <div
                                key={item.short}
                                className={
                                    index === 0
                                        ? recipe.firstFigure
                                        : recipe.figure
                                }
                            >
                                <dt className={recipe.label}>
                                    <HelpPopover
                                        label={item.label}
                                        triggerContent={item.short}
                                    >
                                        <p>{item.label}</p>
                                        {item.absent && <p>{item.absent}</p>}
                                    </HelpPopover>
                                </dt>
                                <dd
                                    className={
                                        item.absent
                                            ? recipe.absent
                                            : recipe.value
                                    }
                                >
                                    {item.href ? (
                                        <a
                                            href={item.href}
                                            className={cotton.linkCurrent[0]}
                                            aria-label={
                                                item.absent || undefined
                                            }
                                        >
                                            <span
                                                className={
                                                    cotton.linkCurrent[1]
                                                }
                                            >
                                                {item.value}
                                            </span>
                                        </a>
                                    ) : (
                                        item.value
                                    )}
                                </dd>
                            </div>
                        ))}
                    </dl>
                </div>
            </div>
        </div>
    );
}
