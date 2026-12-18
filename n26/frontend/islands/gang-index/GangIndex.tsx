import {
    Artwork,
    ButtonLink,
    ColorSwatch,
    Icon,
    Link,
    Text,
    Tooltip,
    type SvgNode,
} from "../../ui";
import { RecordIndex, type EmptyCopy } from "../../ui/RecordListing";
import type { RecordTableControlsProps } from "../../ui/RecordTableControls";
import type { PaginationData } from "../../ui/Pagination";

export type GangRow = {
    id: string;
    name: string;
    type: string;
    artwork: SvgNode | null;
    colour: string;
    href: string;
    owner: string;
    campaignName: string;
    campaignHref: string;
    models: number;
    rating: number;
    credits: number | null;
    equipment: number;
    wealth: number;
};

export type GangIndexProps = {
    filters: RecordTableControlsProps;
    rows: GangRow[];
    total: number;
    pages: PaginationData | null;
    empty: EmptyCopy;
};

function Figure({
    short,
    icon,
    label,
    value,
    unit,
    edge = false,
}: {
    short: string;
    icon?: "users";
    label: string;
    value: number | null;
    unit: string;
    edge?: boolean;
}) {
    return (
        <div
            className={`flex flex-col items-center px-3 ${edge ? "border-r border-box-border" : ""}`}
        >
            <Text as="dt" variant="compactLabel">
                <Tooltip label={label} size="sm">
                    <span
                        tabIndex={0}
                        className="relative z-10 flex cursor-help focus-ring"
                    >
                        {icon ? (
                            <Icon
                                name={icon}
                                className="size-4"
                                strokeWidth={1.8}
                                label={label}
                            />
                        ) : (
                            short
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
                    <Tooltip label="Unlimited credits" size="sm">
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
                    {unit}
                </Text>
            )}
        </div>
    );
}

function Figures({ gang }: { gang: GangRow }) {
    const figures = [
        {
            short: "",
            icon: "users" as const,
            label: "Models in the gang",
            value: gang.models,
            unit: "",
            edge: true,
        },
        { short: "R", label: "Rating", value: gang.rating, unit: "¢" },
        { short: "Cr", label: "Credits", value: gang.credits, unit: "¢" },
        {
            short: "Eq",
            label: "Stashed equipment value",
            value: gang.equipment,
            unit: "¢",
        },
        { short: "W", label: "Wealth", value: gang.wealth, unit: "¢" },
    ];
    return (
        <div className="overflow-x-auto">
            <dl className="flex w-max items-stretch">
                {figures.map((figure) => (
                    <Figure key={figure.label} {...figure} />
                ))}
            </dl>
        </div>
    );
}

function GangRowView({ gang }: { gang: GangRow }) {
    return (
        <div className="relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 px-1 py-3 hover:bg-ink-500/5 @2xl:grid-cols-[minmax(0,1fr)_17rem_9rem]">
            <div className="col-start-1 row-start-1 min-w-0">
                <Text as="div" variant="name">
                    <a
                        href={gang.href}
                        className="n26-row-link rounded-control focus-ring"
                    >
                        {gang.colour && <ColorSwatch color={gang.colour} />}
                        {gang.name}
                    </a>
                </Text>
                <Text variant="supporting">
                    <span className="inline-flex items-center whitespace-nowrap">
                        {gang.type}
                        {gang.artwork && (
                            <Artwork
                                node={gang.artwork}
                                className="ml-[0.25em] n26-icon-inline shrink-0 [--n26-icon-size:1em]"
                            />
                        )}
                    </span>
                    {gang.owner && <span> · {gang.owner}</span>}
                </Text>
                {gang.campaignHref && (
                    <Text variant="supporting" className="relative mt-1">
                        Campaign:{" "}
                        <Link href={gang.campaignHref}>
                            {gang.campaignName}
                        </Link>
                    </Text>
                )}
            </div>
            <div className="col-start-1 row-start-2 min-w-0 justify-self-start @2xl:col-start-2 @2xl:row-start-1">
                <Figures gang={gang} />
            </div>
            <div className="relative col-start-2 row-span-2 row-start-1 flex shrink-0 flex-col items-stretch gap-2 justify-self-end @2xl:col-start-3 @2xl:row-span-1 @2xl:flex-row @2xl:items-center">
                {/* Edit opens the gang sheet. Settings live on the home menu. */}
                <ButtonLink href={gang.href} size="sm" variant="default">
                    Edit
                </ButtonLink>
            </div>
        </div>
    );
}

export function GangIndex(props: GangIndexProps) {
    return (
        <RecordIndex
            {...props}
            rows={props.rows}
            renderRow={(gang) => <GangRowView gang={gang} />}
        />
    );
}
