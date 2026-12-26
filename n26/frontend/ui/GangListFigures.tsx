import { Icon, Text, Tooltip } from "./index";

export type GangListFiguresData = {
    models: number;
    rating: number;
    credits: number | null;
    equipment: number;
    wealth: number;
};

/**
 * Read-only gang list figures for the Dashboard and My gangs. Matches
 * c-n26.wealth with lead="models", starting with the living model count.
 * For the roster breakdown and Trade Points on a gang sheet, use GangFigures.
 */
export function GangListFigures({ gang }: { gang: GangListFiguresData }) {
    const figures = [
        { short: null, label: "Models in the gang", value: gang.models },
        { short: "R", label: "Rating", value: gang.rating },
        { short: "Cr", label: "Credits", value: gang.credits },
        {
            short: "Eq",
            label: "Stashed equipment value",
            value: gang.equipment,
        },
        { short: "W", label: "Wealth", value: gang.wealth },
    ];
    return (
        <div className="overflow-x-auto">
            <dl className="flex w-max items-stretch">
                {figures.map(({ short, label, value }) => (
                    <div
                        key={label}
                        className={`flex flex-col items-center px-3 ${short ? "" : "border-r border-box-border"}`}
                    >
                        <Text
                            as="dt"
                            variant="compactLabel"
                            className="flex cursor-help"
                        >
                            <Tooltip
                                label={label}
                                size="sm"
                                closeOnActivate={false}
                            >
                                <span
                                    tabIndex={0}
                                    className="relative z-10 flex cursor-help focus-ring"
                                >
                                    {short ?? (
                                        <Icon
                                            name="users"
                                            strokeWidth={1.8}
                                            label={label}
                                        />
                                    )}
                                </span>
                            </Tooltip>
                        </Text>
                        {value === null ? (
                            <Text
                                as="dd"
                                variant="supporting"
                                className="whitespace-nowrap"
                            >
                                <Tooltip
                                    label="Unlimited credits"
                                    size="sm"
                                    closeOnActivate={false}
                                >
                                    <span
                                        tabIndex={0}
                                        className="relative z-10 cursor-help focus-ring"
                                    >
                                        —
                                    </span>
                                </Tooltip>
                            </Text>
                        ) : (
                            <Text
                                as="dd"
                                variant="small-strong"
                                className="whitespace-nowrap tabular-nums"
                            >
                                {value}
                                {short && "¢"}
                            </Text>
                        )}
                    </div>
                ))}
            </dl>
        </div>
    );
}
