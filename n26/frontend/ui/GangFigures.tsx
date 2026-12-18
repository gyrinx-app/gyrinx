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
    // A linked value sits immediately below a help button. Extend both targets
    // into the figure's side padding and keep all five values on one baseline.
    const labelClass = data.items.some((item) => item.href)
        ? `${recipe.label} [&_button]:-mx-1 [&_button]:min-w-6 [&_button]:px-1 [&_button]:py-1`
        : recipe.label;
    return (
        <div className={recipe.root}>
            <RosterBreakdown roster={data.roster} />
            <div className={recipe.wealth}>
                {/* Make room for focus outlines above and below the strip. */}
                <div className={`${recipe.scroll} -my-1 py-1`}>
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
                                <dt className={labelClass}>
                                    <HelpPopover
                                        label={`${item.short} (${item.label})`}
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
                                            className={`${cotton.linkCurrent[0]} -mx-1 inline-block min-w-6 px-1 pb-1 text-center`}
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
