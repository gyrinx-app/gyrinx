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

const explanations: Record<string, string> = {
    TP: "Trade points left for this visit to the Trading Post.",
    R: "The value of the gang’s models and their equipment.",
    Cr: "Credits the gang can spend.",
    Eq: "The value of equipment in the stash.",
    W: "The gang’s rating, credits and the value of equipment in the stash.",
};

function FigureLabel({ item }: { item: GangFiguresData["items"][number] }) {
    const recipe = cotton.gangFigures;
    const tradePoints = item.short === "TP";
    const label = item.short === "Eq" ? "Stash" : item.label;
    return (
        <HelpPopover
            placement="top"
            label={tradePoints ? `${label}, ${item.short}` : label}
            triggerContent={
                tradePoints ? (
                    <>
                        <span className={recipe.shortLabel}>{item.short}</span>
                        <span className={recipe.wideLabel}>{label}</span>
                    </>
                ) : (
                    label
                )
            }
        >
            <p>{item.absent || explanations[item.short] || label}</p>
        </HelpPopover>
    );
}

export function GangFigures({ data }: { data: GangFiguresData }) {
    const recipe = cotton.gangFigures;
    // A linked value sits immediately below a help button. Extend both targets
    // into the figure's side padding and keep all five values on one baseline.
    const labelClass = `${recipe.label} [&_button]:-mx-0.5 [&_button]:min-w-6 [&_button]:px-0.5 lg:[&_button]:-mx-1 lg:[&_button]:px-1 [&_button]:py-1 [&_button>span]:decoration-ink-400 [&_button>span]:underline-offset-3`;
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
                                    <FigureLabel item={item} />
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
                                            className={`${cotton.link[0]} -mx-0.5 inline-block min-w-6 px-0.5 pb-1 text-center lg:-mx-1 lg:px-1`}
                                            aria-label={
                                                item.absent || undefined
                                            }
                                        >
                                            <span className={cotton.link[1]}>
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
