import { FighterTexture } from "../../pixel-texture";
import { Fragment, useState, type MouseEvent, type ReactNode } from "react";
import {
    Badge,
    Breadcrumbs,
    ButtonLink,
    Callout,
    Card,
    Icon,
    InlineGroup,
    isModelCard,
    Link,
    ModelCard,
    ModelCardBody,
    PageFrame,
    RichText,
    SectionHeading,
    Stack,
    Tabs,
    Text,
    type ModelCardData,
    type RichTextNode,
} from "../../ui";

export type CrewModelCard = {
    card: ModelCardData;
    notes: RichTextNode[];
    lore: RichTextNode[];
};

export type CrewLine = {
    id: string;
    name: string;
    cardName: string;
    source: string;
    cardSource: string;
    override: boolean;
    missingEquipment: boolean;
    model: CrewModelCard | null;
    pets: CrewModelCard[];
};

export type CrewSheetProps = {
    kind: "cards";
    campaignName: string;
    campaignUrl: string;
    battleName: string;
    battleUrl: string;
    battleDate: string;
    gangName: string;
    sheetHref: string;
    editorHref: string;
    displayHref: string;
    recoveryKey: string;
    revision: number;
    confirmed: boolean;
    starting: CrewLine[];
    reserves: CrewLine[];
    startingRating: number;
    reserveRating: number;
};

function isWriting(value: unknown): value is RichTextNode {
    if (typeof value === "string") return true;
    if (!value || typeof value !== "object") return false;
    const node = value as Exclude<RichTextNode, string>;
    return (
        typeof node.tag === "string" &&
        !!node.attributes &&
        Array.isArray(node.children) &&
        node.children.every(isWriting)
    );
}

function isSavedCard(value: CrewModelCard) {
    return (
        !!value &&
        isModelCard(value.card) &&
        !value.card.stored.renameHref &&
        !value.card.stored.statusHref &&
        Array.isArray(value.lore) &&
        value.lore.every(isWriting) &&
        Array.isArray(value.notes) &&
        value.notes.every(isWriting)
    );
}

function isLine(line: CrewLine) {
    return (
        !!line &&
        [line.id, line.name, line.cardName, line.source, line.cardSource].every(
            (text) => typeof text === "string",
        ) &&
        typeof line.override === "boolean" &&
        typeof line.missingEquipment === "boolean" &&
        (line.model === null || isSavedCard(line.model)) &&
        Array.isArray(line.pets) &&
        line.pets.every(isSavedCard)
    );
}

export function isSheet(value: unknown): value is CrewSheetProps {
    if (!value || typeof value !== "object") return false;
    const cards = value as CrewSheetProps;
    return (
        cards.kind === "cards" &&
        typeof cards.battleDate === "string" &&
        typeof cards.startingRating === "number" &&
        typeof cards.reserveRating === "number" &&
        Array.isArray(cards.starting) &&
        cards.starting.every(isLine) &&
        Array.isArray(cards.reserves) &&
        cards.reserves.every(isLine)
    );
}

function SavedCard({ model }: { model: CrewModelCard }) {
    const { card, lore, notes } = model;
    const [panel, setPanel] = useState("card");
    const writing = [
        { id: "lore", label: "Lore", content: lore },
        { id: "notes", label: "Notes", content: notes },
    ].filter((item) => item.content.length > 0);
    return (
        <ModelCard card={card} csrfToken="" frozen>
            {writing.length ? (
                <Tabs
                    label={`${card.name} card panels`}
                    variant="segmented"
                    stripBackground={<FighterTexture part="tabs" />}
                    fill
                    size="sm"
                    value={panel}
                    onChange={setPanel}
                    tabs={[
                        {
                            id: "card",
                            label: "Card",
                            content: <ModelCardBody {...card} />,
                        },
                        ...writing.map(({ id, label, content }) => ({
                            id,
                            label,
                            content: (
                                <div className="px-4 py-3">
                                    <RichText content={content} />
                                </div>
                            ),
                        })),
                    ]}
                />
            ) : undefined}
        </ModelCard>
    );
}

function Caption({ title, children }: { title: string; children: ReactNode }) {
    return (
        <div className="flex flex-wrap items-center justify-between gap-2 border border-b-0 border-box-border bg-ink-500/5 px-4 py-2">
            <Text as="span" variant="fine">
                {title}
            </Text>
            <Text as="span" variant="caption">
                {children}
            </Text>
        </div>
    );
}

function CrewGroup({ label, members }: { label: string; members: CrewLine[] }) {
    if (!members.length) return null;
    return (
        <Stack as="section" spacing="compact" aria-label={label}>
            <SectionHeading level={2}>
                {label}{" "}
                <Text as="span" variant="supporting-label">
                    {members.length}
                </Text>
            </SectionHeading>
            <div className="grid auto-rows-min grid-cols-1 items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
                {members.map((line) => (
                    <Fragment key={line.id}>
                        <div className="min-w-0 break-inside-avoid">
                            <Caption title={line.cardName}>
                                {line.source}
                                {line.cardSource === "override"
                                    ? " · Card overridden"
                                    : line.cardSource === "random"
                                      ? " · Random card"
                                      : ""}
                            </Caption>
                            {line.model ? (
                                <SavedCard model={line.model} />
                            ) : (
                                <Card>
                                    <Text variant="name">{line.name}</Text>
                                    <Text variant="supporting">
                                        This model is no longer on the roster.
                                    </Text>
                                </Card>
                            )}
                            {line.missingEquipment && (
                                <Callout>
                                    The card omits saved equipment that is no
                                    longer on this model.
                                </Callout>
                            )}
                            {line.override && (
                                <Text className="mt-2" variant="caption">
                                    Selected with an availability override.
                                </Text>
                            )}
                        </div>
                        {line.pets.map((pet) => (
                            <div
                                className="min-w-0 break-inside-avoid"
                                key={pet.card.stored.id}
                            >
                                <Caption title="Pet">
                                    Goes with its owner. Does not count towards
                                    the crew.
                                </Caption>
                                <SavedCard model={pet} />
                            </div>
                        ))}
                    </Fragment>
                ))}
            </div>
        </Stack>
    );
}

export function CrewSheet({
    page,
    onEdit,
    busy,
}: {
    page: CrewSheetProps;
    onEdit: (event: MouseEvent<HTMLAnchorElement>) => void;
    busy: boolean;
}) {
    const { starting, reserves, startingRating, reserveRating } = page;
    return (
        <PageFrame
            title={`${page.gangName} crew`}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: page.campaignName, href: page.campaignUrl },
                        { label: page.battleName, href: page.battleUrl },
                        { label: "Crew" },
                    ]}
                />
            }
            lead={
                <span className="inline-flex flex-wrap items-center gap-x-2">
                    <Link href={page.battleUrl} tone="muted">
                        <Icon name="chevron-left" className="inline size-4" />{" "}
                        {page.battleName}
                    </Link>
                    {" · "}
                    {page.battleDate}
                </span>
            }
            actions={
                <InlineGroup>
                    {page.editorHref && (
                        <ButtonLink
                            href={page.editorHref}
                            onClick={onEdit}
                            busy={busy}
                        >
                            <Icon name="pencil" className="size-4" /> Edit crew
                        </ButtonLink>
                    )}
                    <ButtonLink href={page.sheetHref + "?print=1"}>
                        <Icon name="printer" className="size-4" /> Print
                    </ButtonLink>
                </InlineGroup>
            }
        >
            {!page.confirmed && (
                <div>
                    <Badge color="amber">Draft</Badge>
                </div>
            )}
            <Card>
                <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                    <div>
                        <Text as="dt" variant="supporting">
                            Starting crew
                        </Text>
                        <Text
                            as="dd"
                            variant="prominent"
                            className="tabular-nums"
                        >
                            {starting.length}
                        </Text>
                    </div>
                    <div>
                        <Text as="dt" variant="supporting">
                            Reinforcements
                        </Text>
                        <Text
                            as="dd"
                            variant="prominent"
                            className="tabular-nums"
                        >
                            {reserves.length}
                            {!!reserves.length && (
                                <Text
                                    as="span"
                                    variant="supporting"
                                    className="ml-2"
                                >
                                    · {reserveRating}¢
                                </Text>
                            )}
                        </Text>
                    </div>
                    <div>
                        <Text as="dt" variant="supporting">
                            Crew rating
                        </Text>
                        <Text
                            as="dd"
                            variant="prominent"
                            className="tabular-nums"
                        >
                            {startingRating}¢
                        </Text>
                    </div>
                </dl>
            </Card>
            <CrewGroup label="Starting crew" members={starting} />
            <CrewGroup label="Reinforcements" members={reserves} />
            {!starting.length && !reserves.length && (
                <Text variant="supporting">
                    No models selected yet.
                    {page.editorHref && " Edit the crew to select models."}
                </Text>
            )}
        </PageFrame>
    );
}
