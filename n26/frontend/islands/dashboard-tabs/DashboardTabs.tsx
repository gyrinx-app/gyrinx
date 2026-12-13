import { useEffect, useState, type ReactNode } from "react";
import {
    ActionMenu,
    Artwork,
    Button,
    Card,
    ColorSwatch,
    Icon,
    Link,
    RecordTableControls,
    SectionHeading,
    Tabs,
    Text,
    Tooltip,
    UserLink,
    type BadgeMark,
    type ListingFilter,
    type RecordTableControlsProps,
    type SvgNode,
} from "../../ui";

type Person = { name: string; href: string; badge: string | null };
type RecordRow = { id: string; name: string; type: string; href: string };
type Gang = RecordRow & {
    artwork: SvgNode | null;
    colour: string;
    editHref: string;
    printHref: string;
    campaignName: string;
    campaignHref: string;
    models: number;
    rating: number;
    credits: number | null;
    equipment: number;
    wealth: number;
};
type Campaign = RecordRow & {
    owner: Person | null;
    status: string;
    gangs: number;
    battles: number;
};
type Invitation = {
    id: string;
    name: string;
    href: string;
    answerHref: string;
    owner: Person | null;
    message: string;
};

export type DashboardTabsProps = {
    selected: string;
    tabs: string[];
    query: string;
    gangFilters: RecordTableControlsProps;
    campaignFilters: RecordTableControlsProps;
    newGangHref: string;
    newCampaignHref: string;
    gangs: Gang[];
    campaigns: Campaign[];
    invitations: Invitation[];
    badges: Record<string, BadgeMark>;
    csrfToken: string;
    returnHref: string;
};

function RecordList<Row extends RecordRow>({
    controls,
    rows,
    empty,
    draw,
}: {
    controls: RecordTableControlsProps;
    rows: Row[];
    empty: ReactNode;
    draw: (row: Row) => ReactNode;
}) {
    const [filter, setFilter] = useState<ListingFilter>({
        query: controls.query,
        types: null,
    });
    const query = filter.query.trim().toLowerCase();
    const visible = rows.filter(
        (row) =>
            (filter.types === null || filter.types.includes(row.type)) &&
            (!query ||
                query === controls.query.toLowerCase() ||
                `${row.name} ${row.type}`.toLowerCase().includes(query)),
    );
    return (
        <div className="flex flex-col gap-3">
            <RecordTableControls {...controls} onFilter={setFilter} />
            <Text variant="supporting">
                <strong className="tabular-nums">{visible.length}</strong>{" "}
                {visible.length === 1 ? controls.singular : controls.noun}
            </Text>
            <div className="@container divide-y divide-box-border border-y border-box-border">
                {visible.map((row) => (
                    <div key={row.id}>{draw(row)}</div>
                ))}
            </div>
            {!visible.length && (
                <Text variant="supporting" className="py-6 text-center">
                    {filter.query !== controls.query || filter.types !== null
                        ? `No ${controls.noun} match your filters.`
                        : empty}
                </Text>
            )}
        </div>
    );
}

function RowName({ row, leading }: { row: RecordRow; leading?: ReactNode }) {
    return (
        <Text as="div" variant="name">
            <Link
                href={row.href}
                tone="current"
                className="n26-row-link rounded-control focus-ring"
            >
                {leading}
                {row.name}
            </Link>
        </Text>
    );
}

function Figures({ gang }: { gang: Gang }) {
    const figures = [
        { short: "", label: "Models in the gang", value: gang.models },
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
        <div className="min-w-0 overflow-x-auto">
            <dl className="flex w-max items-stretch">
                {figures.map(({ short, label, value }) => (
                    <div
                        key={label}
                        className={`flex flex-col items-center px-3 ${short ? "" : "border-r border-box-border"}`}
                    >
                        <Text as="dt" variant="compactLabel">
                            <Tooltip label={label} size="sm">
                                <span
                                    tabIndex={0}
                                    className="relative z-10 flex cursor-help focus-ring"
                                >
                                    {short || (
                                        <Icon
                                            name="users"
                                            className="size-4"
                                            label={label}
                                        />
                                    )}
                                </span>
                            </Tooltip>
                        </Text>
                        {value === null ? (
                            <Text as="dd" variant="supporting">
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
                                variant="small"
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

function GangRow({ gang }: { gang: Gang }) {
    const menu = [
        { label: "View gang", href: gang.href },
        { label: "Edit gang settings", href: gang.editHref },
        { label: "Print", href: gang.printHref },
    ];
    return (
        <div className="relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 px-1 py-3 hover:bg-ink-500/5 @2xl:grid-cols-[minmax(0,1fr)_20rem_auto]">
            <div className="col-start-1 row-start-1 min-w-0">
                <RowName
                    row={gang}
                    leading={<ColorSwatch color={gang.colour} />}
                />
                <Text variant="supporting">
                    {gang.type}
                    {gang.campaignHref && (
                        <>
                            {" · "}
                            <Link href={gang.campaignHref} className="relative">
                                {gang.campaignName}
                            </Link>
                        </>
                    )}
                </Text>
            </div>
            <div className="col-start-1 row-start-2 flex min-w-0 items-center gap-3 justify-self-start @2xl:col-start-2 @2xl:row-start-1">
                {gang.artwork ? (
                    <Artwork
                        node={gang.artwork}
                        className="n26-icon-inline [--n26-icon-size:2.25rem]"
                        tone="ink"
                    />
                ) : (
                    <span
                        className="hidden @2xl:inline-flex"
                        aria-hidden="true"
                    />
                )}
                <Figures gang={gang} />
            </div>
            <div className="relative col-start-2 row-span-2 row-start-1 justify-self-end @2xl:col-start-3 @2xl:row-span-1">
                <ActionMenu
                    label={`Actions for ${gang.name}`}
                    align="end"
                    variant="ghost"
                    items={menu.map((item) => ({
                        ...item,
                        tone: "default",
                        separatorBefore: false,
                    }))}
                />
            </div>
        </div>
    );
}

function PersonName({
    person,
    badges,
}: {
    person: Person;
    badges: DashboardTabsProps["badges"];
}) {
    return (
        <UserLink
            name={person.name}
            href={person.href}
            badge={person.badge ? badges[person.badge] : null}
        />
    );
}

function CampaignRow({
    row,
    badges,
}: {
    row: Campaign;
    badges: DashboardTabsProps["badges"];
}) {
    return (
        <div className="relative grid grid-cols-1 items-center gap-x-4 gap-y-2 px-1 py-3 hover:bg-ink-500/5 @2xl:grid-cols-[minmax(0,1fr)_20rem]">
            <div className="min-w-0">
                <RowName row={row} />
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
                        {row.gangs === 1 ? "gang" : "gangs"}
                    </Text>
                </span>
                <span>
                    {row.battles}{" "}
                    <Text as="span" variant="supporting">
                        {row.battles === 1 ? "battle" : "battles"}
                    </Text>
                </span>
            </Text>
        </div>
    );
}

function Invitations({
    invitations,
    badges,
    csrfToken,
    returnHref,
}: Pick<
    DashboardTabsProps,
    "invitations" | "badges" | "csrfToken" | "returnHref"
>) {
    if (!invitations.length) return null;
    return (
        <section className="flex flex-col gap-2">
            <SectionHeading level={2} variant="supporting-label">
                Invitations
            </SectionHeading>
            <ul className="grid max-w-4xl gap-4 md:grid-cols-2">
                {invitations.map((invitation) => (
                    <li key={invitation.id}>
                        <Card>
                            <div className="flex h-full flex-col items-start gap-4">
                                <div className="min-w-0 flex-1">
                                    <Text variant="name">
                                        <Link
                                            href={invitation.href}
                                            tone="current"
                                        >
                                            {invitation.name}
                                        </Link>
                                    </Text>
                                    <Text variant="supporting">
                                        from{" "}
                                        {invitation.owner ? (
                                            <PersonName
                                                person={invitation.owner}
                                                badges={badges}
                                            />
                                        ) : (
                                            "an arbitrator"
                                        )}
                                    </Text>
                                    {invitation.message && (
                                        <blockquote className="mt-3 whitespace-pre-wrap border-l-2 border-box-border pl-3">
                                            <Text variant="supporting">
                                                {invitation.message}
                                            </Text>
                                        </blockquote>
                                    )}
                                </div>
                                <form
                                    action={invitation.answerHref}
                                    method="post"
                                    className="mt-auto flex shrink-0 items-center gap-3"
                                >
                                    <input
                                        type="hidden"
                                        name="csrfmiddlewaretoken"
                                        value={csrfToken}
                                    />
                                    <input
                                        type="hidden"
                                        name="next"
                                        value={returnHref}
                                    />
                                    <Button
                                        type="submit"
                                        name="answer"
                                        value="accept"
                                        size="sm"
                                        variant="success"
                                    >
                                        Accept
                                    </Button>
                                    <Button
                                        type="submit"
                                        name="answer"
                                        value="decline"
                                        size="sm"
                                        variant="danger-outlined"
                                    >
                                        Decline
                                    </Button>
                                </form>
                            </div>
                        </Card>
                    </li>
                ))}
            </ul>
        </section>
    );
}

export function DashboardTabs(props: DashboardTabsProps) {
    const [selected, setSelected] = useState(props.selected);
    const [returnHref, setReturnHref] = useState(props.returnHref);

    useEffect(() => {
        function restore() {
            const url = new URL(window.location.href);
            const tab = url.searchParams.get("tab");
            setSelected(
                props.tabs.find((name) => name === tab) ?? props.tabs[0],
            );
            setReturnHref(url.pathname + url.search);
        }
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, [props.tabs]);

    function choose(tab: string) {
        const url = new URL(window.location.href);
        url.searchParams.set("tab", tab);
        window.history.replaceState(window.history.state, "", url);
        setSelected(tab);
        setReturnHref(url.pathname + url.search);
    }

    return (
        <Tabs
            label="Home sections"
            value={selected}
            onChange={choose}
            mobile={{
                visibleLimit: 3,
                heading: "Which tab",
                menuLabel: "Other tabs",
                placeholder: "Search tabs",
            }}
            tabs={[
                {
                    id: "Gangs",
                    label: "Gangs",
                    content: (
                        <RecordList
                            controls={props.gangFilters}
                            rows={props.gangs}
                            draw={(gang) => <GangRow gang={gang} />}
                            empty={
                                props.query ? (
                                    "No gangs match that. Try a shorter search."
                                ) : (
                                    <>
                                        No gangs yet —{" "}
                                        <Link href={props.newGangHref}>
                                            Create one
                                        </Link>
                                        .
                                    </>
                                )
                            }
                        />
                    ),
                },
                {
                    id: "Campaigns",
                    label: "Campaigns",
                    icon: props.invitations.length > 0 && (
                        <span className="inline-block size-2 rounded-full bg-accent align-middle" />
                    ),
                    content: (
                        <div className="flex flex-col gap-8">
                            <Invitations {...props} returnHref={returnHref} />
                            <RecordList
                                controls={props.campaignFilters}
                                rows={props.campaigns}
                                draw={(row) => (
                                    <CampaignRow
                                        row={row}
                                        badges={props.badges}
                                    />
                                )}
                                empty={
                                    <>
                                        No campaigns yet —{" "}
                                        <Link href={props.newCampaignHref}>
                                            set one up
                                        </Link>
                                        .
                                    </>
                                }
                            />
                        </div>
                    ),
                },
                {
                    id: "Content Packs",
                    label: "Content packs",
                    content: (
                        <div className="py-16 text-center">
                            <Text variant="name">Coming soon</Text>
                            <Text variant="muted" className="mt-1">
                                We're working hard on it.
                            </Text>
                        </div>
                    ),
                },
            ]}
        />
    );
}
