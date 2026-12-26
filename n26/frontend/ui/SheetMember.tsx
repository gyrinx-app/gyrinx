import { useContext, type MouseEvent } from "react";
import {
    ActionMenu,
    type ActionMenuProps,
    type ModelCardData,
    type RichTextNode,
    ButtonLink,
    CardControlsContext,
    Icon,
    Link,
    ModelCard,
    ModelCardTools,
    Text,
    Tooltip,
} from "./index";
import { FighterTexture } from "../pixel-texture";
import { StatusTrigger } from "./ModelCard";
import { ModelCardTabs, type ModelCardTabsProps } from "./ModelCardTabs";
type Writing = { written: boolean; content: RichTextNode[] };
export type Member = {
    card: ModelCardData;
    ownerHref: string;
    ownedBy: string | null;
    editHref: string;
    equipHref: string;
    actions: string[];
    menu: ActionMenuProps | null;
    notes: Writing;
    lore: Writing;
};

export type OpenLink = (event: MouseEvent<HTMLAnchorElement>) => void;

export function SheetMember({
    member,
    linkHeader = false,
    plain = false,
    initialPanel,
    onPanelChange,
    csrfToken,
    pending,
    openStatus,
    frozen,
}: {
    member: Member;
    linkHeader?: boolean;
    onPanelChange?: ModelCardTabsProps["onPanelChange"];
    plain?: boolean;
    initialPanel?: ModelCardTabsProps["initialPanel"];
    csrfToken: string;
    pending: string;
    openStatus: OpenLink;
    frozen: boolean;
}) {
    const { card, editHref, equipHref, actions, ownerHref, ownedBy } = member;
    const controls = useContext(CardControlsContext);
    const { statusHref, statusLabel, statusColour } = card.stored;
    return (
        <ModelCard
            card={card}
            editHref={linkHeader ? editHref : undefined}
            csrfToken={csrfToken}
            frozen={frozen}
            onChoiceVisibility={controls?.onChoiceVisibility}
            ownerAction={
                ownerHref &&
                ownedBy && (
                    <Tooltip size="sm" label={`Owned by ${ownedBy}`}>
                        <ButtonLink
                            size="xs"
                            variant="ghost"
                            compact
                            href={ownerHref}
                            aria-label={`Owned by ${ownedBy}`}
                        >
                            <span className="n26-icon-only">
                                <Icon name="cat" className="size-3.5" />
                            </span>
                        </ButtonLink>
                    </Tooltip>
                )
            }
            statusAction={
                statusHref ? (
                    <StatusTrigger
                        href={statusHref}
                        label={statusLabel}
                        colour={statusColour}
                        pending={pending === statusHref}
                        open={openStatus}
                    />
                ) : null
            }
            plain={plain}
            toolsInTabs
        >
            <div className="n26-model-card-below">
                {actions.length > 0 && (
                    <Link
                        href={editHref + "#actions"}
                        tone="current"
                        underline="none"
                        className="flex items-center gap-2 border-b border-box-border bg-blue-50 px-2 py-2 hover:bg-blue-100/70 dark:bg-blue-950/20 dark:hover:bg-blue-950/35 [&>span]:flex [&>span]:min-w-0 [&>span]:flex-1 [&>span]:items-center [&>span]:gap-2"
                        aria-label={`Actions available for ${card.name}: ${actions.join(", ")}`}
                    >
                        <Icon
                            name="circle-fading-arrow-up"
                            className="size-4 shrink-0"
                        />
                        <Text
                            as="span"
                            variant="small-label"
                            className="min-w-0 flex-1"
                        >
                            {actions.length > 1
                                ? "Multiple actions available"
                                : actions[0]}
                        </Text>
                        {actions.length === 1 && (
                            <Text as="span" variant="caption">
                                Available
                            </Text>
                        )}
                        <Icon
                            name="arrow-right"
                            className="size-3.5 shrink-0"
                        />
                    </Link>
                )}
                <ModelCardTabs
                    card={card}
                    notes={{ ...member.notes, editHref }}
                    lore={{ ...member.lore, editHref }}
                    actions={
                        (card.stored.imageHref ||
                            card.stored.modelCardsHref ||
                            equipHref ||
                            editHref ||
                            member.menu) && (
                            <>
                                <ModelCardTools stored={card.stored} />
                                {equipHref && (
                                    <ButtonLink
                                        size="xs"
                                        variant="ghost"
                                        compact
                                        href={equipHref}
                                    >
                                        Equip
                                    </ButtonLink>
                                )}
                                {editHref && (
                                    <ButtonLink
                                        size="xs"
                                        variant="ghost"
                                        compact
                                        href={editHref}
                                    >
                                        Edit
                                    </ButtonLink>
                                )}
                                {member.menu && (
                                    <ActionMenu
                                        {...member.menu}
                                        background={
                                            <FighterTexture part="menu" />
                                        }
                                    />
                                )}
                            </>
                        )
                    }
                    initialPanel={initialPanel}
                    onPanelChange={onPanelChange}
                />
            </div>
        </ModelCard>
    );
}
