import { useLayoutEffect, type ComponentProps } from "react";
import {
    CountBadge,
    DividedList,
    DividedListItem,
    FormSection,
    Icon,
    InlineGroup,
    Link,
    PageFrame,
    QuickSwitcher,
    RichText,
    Stack,
    Table,
    Text,
    type QuickSwitcherProps,
    type RichTextNode,
} from "../../ui";

type IconName = ComponentProps<typeof Icon>["name"];

type Destination = {
    key: string;
    label: string;
    href: string;
    icon: IconName;
    featured: boolean;
};

type NestedRow = {
    label: string;
    href: string;
    notes: string[];
};

type Kind = {
    kind: string;
    label: string;
    href: string;
    summary: RichTextNode[];
    count: number;
    rows: NestedRow[];
};

type Family = {
    id: string;
    label: string;
    kinds: Kind[];
};

export type AuthoringIndexProps = {
    title: string;
    destinations: Destination[];
    stagedCount: number;
    families: Family[];
    switcher: QuickSwitcherProps;
};

function DestinationLink({
    item,
    stagedCount,
}: {
    item: Destination;
    stagedCount: number;
}) {
    return (
        <DividedListItem>
            <InlineGroup>
                <Icon
                    name={item.icon}
                    tone={item.featured ? "accent" : "muted"}
                />
                <Link href={item.href} tone="current" underline="none">
                    {item.featured ? (
                        <Text as="span" variant="strong">
                            {item.label}
                        </Text>
                    ) : (
                        item.label
                    )}
                </Link>
                {item.key === "staged" && (
                    <span data-staged={stagedCount ? "waiting" : "none"}>
                        {stagedCount ? (
                            <CountBadge
                                count={stagedCount}
                                label="awaiting publication"
                            />
                        ) : (
                            <Text as="span" variant="caption">
                                Nothing is staged.
                            </Text>
                        )}
                    </span>
                )}
            </InlineGroup>
        </DividedListItem>
    );
}

function revealHashTarget() {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (id) document.getElementById(id)?.scrollIntoView();
}

export function AuthoringIndex(props: AuthoringIndexProps) {
    useLayoutEffect(revealHashTarget, []);
    return (
        <PageFrame title={props.title} breadcrumb={null}>
            <div className="mt-5 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
                <nav
                    aria-label="Quick links"
                    className="lg:sticky lg:top-20 lg:col-start-2 lg:row-start-1"
                >
                    <FormSection boxed title="Quick links">
                        <DividedList>
                            {props.destinations.map((item) => (
                                <DestinationLink
                                    key={item.key}
                                    item={item}
                                    stagedCount={props.stagedCount}
                                />
                            ))}
                        </DividedList>
                    </FormSection>
                </nav>
                <div className="min-w-0 lg:col-start-1 lg:row-start-1">
                    <FormSection title="Content types">
                        <Stack>
                            <InlineGroup>
                                <QuickSwitcher {...props.switcher} />
                            </InlineGroup>
                            <nav aria-label="Content types">
                                <InlineGroup>
                                    {props.families.map((family) => (
                                        <Link
                                            key={family.id}
                                            href={`#${family.id}`}
                                        >
                                            {family.label}
                                        </Link>
                                    ))}
                                </InlineGroup>
                            </nav>
                            <Table>
                                <thead>
                                    <tr>
                                        <th scope="col">Kind</th>
                                        <th
                                            scope="col"
                                            className="hidden sm:table-cell"
                                        >
                                            What it is
                                        </th>
                                        <th scope="col" className="text-right">
                                            Rows
                                        </th>
                                    </tr>
                                </thead>
                                {props.families.map((family) => (
                                    <tbody
                                        key={family.id}
                                        id={family.id}
                                        tabIndex={-1}
                                        className="scroll-mt-20"
                                    >
                                        <tr>
                                            <th scope="colgroup" colSpan={3}>
                                                {family.label}
                                            </th>
                                        </tr>
                                        {family.kinds.map((entry) => (
                                            <KindRows
                                                key={entry.kind}
                                                entry={entry}
                                            />
                                        ))}
                                    </tbody>
                                ))}
                            </Table>
                        </Stack>
                    </FormSection>
                </div>
            </div>
        </PageFrame>
    );
}

function KindRows({ entry }: { entry: Kind }) {
    return (
        <>
            <tr>
                <td>
                    <Link href={entry.href}>{entry.label}</Link>
                </td>
                <td className="hidden sm:table-cell">
                    {entry.summary.length > 0 && (
                        <RichText
                            content={entry.summary}
                            className="rich-text"
                        />
                    )}
                </td>
                <td className="text-right">{entry.count}</td>
            </tr>
            {entry.rows.map((row) => (
                <tr key={row.href}>
                    <td>
                        <Link href={row.href}>{row.label}</Link>
                    </td>
                    <td className="hidden sm:table-cell">
                        {row.notes.length > 0 && (
                            <Text variant="muted">{row.notes.join(" · ")}</Text>
                        )}
                    </td>
                    <td></td>
                </tr>
            ))}
        </>
    );
}
