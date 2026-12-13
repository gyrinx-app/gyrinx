import {
    Button,
    Card,
    Link,
    SectionHeading,
    Text,
    UserLink,
    type BadgeMark,
} from "../../ui";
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

type Invitation = {
    id: string;
    name: string;
    href: string;
    answerHref: string;
    owner: Person | null;
    message: string;
};

export type CampaignIndexProps = {
    filters: RecordTableControlsProps;
    rows: CampaignRow[];
    invitations: Invitation[];
    badges: Record<string, BadgeMark>;
    csrfToken: string;
    returnHref: string;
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

function Invitations({
    invitations,
    badges,
    csrfToken,
    returnHref,
}: Pick<
    CampaignIndexProps,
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

export function CampaignIndex(props: CampaignIndexProps) {
    return (
        <div className="flex flex-col gap-8">
            <Invitations {...props} />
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
        </div>
    );
}
