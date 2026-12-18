import { Text, UserLink, type BadgeMark } from "../../ui";
import type { PaginationData } from "../../ui/Pagination";
import { RecordIndex, type EmptyCopy } from "../../ui/RecordListing";
import type { RecordTableControlsProps } from "../../ui/RecordTableControls";

type Person = { name: string; href: string; badge: string | null };

export type CampaignRow = {
    id: string;
    name: string;
    href: string;
    owner: Person | null;
    type: string;
    status: string;
    gangs: number;
    battles: number;
};

export type CampaignIndexProps = {
    filters: RecordTableControlsProps;
    rows: CampaignRow[];
    badges: Record<string, BadgeMark>;
    total: number;
    pages: PaginationData | null;
    empty: EmptyCopy;
};

function PersonName({
    person,
    badges,
}: {
    person: Person;
    badges: CampaignIndexProps["badges"];
}) {
    return (
        <UserLink
            name={person.name}
            href={person.href}
            badge={person.badge ? badges[person.badge] : null}
        />
    );
}

function noun(count: number, one: string, many: string) {
    return count === 1 ? one : many;
}

function CampaignRowView({
    row,
    badges,
}: {
    row: CampaignRow;
    badges: CampaignIndexProps["badges"];
}) {
    return (
        <div className="relative grid grid-cols-1 items-center gap-x-4 gap-y-2 px-1 py-3 hover:bg-ink-500/5 @2xl:grid-cols-[minmax(0,1fr)_20rem]">
            <div className="min-w-0">
                <Text as="div" variant="name">
                    <a
                        href={row.href}
                        className="n26-row-link rounded-control focus-ring"
                    >
                        {row.name}
                    </a>
                </Text>
                <Text variant="supporting">
                    {row.type}
                    {row.owner && (
                        <>
                            {" "}
                            ·{" "}
                            <span className="relative">
                                <PersonName
                                    person={row.owner}
                                    badges={badges}
                                />
                            </span>
                        </>
                    )}
                </Text>
            </div>
            <Text
                as="div"
                variant="small"
                className="flex flex-wrap items-center gap-x-4 gap-y-1 tabular-nums"
            >
                <Text as="span" variant="supporting">
                    {row.status}
                </Text>
                <span>
                    {row.gangs}{" "}
                    <Text as="span" variant="supporting">
                        {noun(row.gangs, "gang", "gangs")}
                    </Text>
                </span>
                <span>
                    {row.battles}{" "}
                    <Text as="span" variant="supporting">
                        {noun(row.battles, "battle", "battles")}
                    </Text>
                </span>
            </Text>
        </div>
    );
}

export function CampaignIndex(props: CampaignIndexProps) {
    return (
        <RecordIndex
            filters={props.filters}
            total={props.total}
            pages={props.pages}
            empty={props.empty}
            rows={props.rows}
            renderRow={(row) => (
                <CampaignRowView row={row} badges={props.badges} />
            )}
        />
    );
}
