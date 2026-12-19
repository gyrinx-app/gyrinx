import { type MouseEvent } from "react";
import {
    Alert,
    Breadcrumbs,
    ButtonLink,
    HelpPopover,
    InlineGroup,
    ModelCard,
    PageFrame,
    SectionHeading,
    SplitRow,
    Stack,
    Text,
} from "../../ui";
import type { CardsPage, Task } from "./cards";

export function Trail({
    page,
    action,
    onClose,
}: {
    page: CardsPage;
    action: Task["action"];
    onClose?: (event: MouseEvent) => void;
}) {
    return (
        <Breadcrumbs
            items={[
                { label: page.gangName, href: page.gangHref },
                { label: page.modelName, href: page.modelHref },
                ...(action
                    ? [
                          {
                              label: "Model cards",
                              href: page.href,
                              onClick: onClose,
                          },
                          {
                              label:
                                  action === "create"
                                      ? "Add"
                                      : action === "edit"
                                        ? "Edit"
                                        : "Remove",
                          },
                      ]
                    : [{ label: "Model cards" }]),
            ]}
        />
    );
}

export function CardList({
    page,
    warning,
    open,
}: {
    page: CardsPage;
    warning: string;
    open: (event: MouseEvent, task: Task) => void;
}) {
    const add = (event: MouseEvent) =>
        open(event, { action: "create", current: "" });
    return (
        <PageFrame
            title="Model cards"
            breadcrumb={<Trail page={page} action="" />}
            lead="Choose which weapons and wargear to take into battle. Each card’s rating includes only the equipment on that card."
            actions={
                <ButtonLink
                    id="add-model-card"
                    href={page.createHref}
                    variant="primary"
                    onClick={add}
                >
                    Add model card
                </ButtonLink>
            }
        >
            {warning && <Alert tone="warning">{warning}</Alert>}
            {page.cards.length === 1 && (
                <Text variant="supporting">
                    All equipment is always available. Add a named card to take
                    a smaller selection into battle.
                </Text>
            )}
            <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-2">
                {page.cards.map((item) => {
                    const { id, name, warning } = item;
                    const label = "card-heading-" + (id || "all");
                    return (
                        <Stack as="section" key={id} aria-labelledby={label}>
                            <SplitRow>
                                <InlineGroup>
                                    <SectionHeading
                                        level={2}
                                        id={label}
                                        className="[overflow-wrap:anywhere]"
                                    >
                                        {name}
                                    </SectionHeading>
                                    {warning && (
                                        <HelpPopover
                                            label={warning.label}
                                            tone={warning.tone}
                                        >
                                            <Stack spacing="compact">
                                                {warning.paragraphs.map(
                                                    (line) => (
                                                        <Text
                                                            variant="small"
                                                            key={line}
                                                        >
                                                            {line}
                                                        </Text>
                                                    ),
                                                )}
                                                <ButtonLink
                                                    href={warning.cta.href}
                                                    onClick={add}
                                                    size="sm"
                                                    variant="text"
                                                >
                                                    {warning.cta.label}
                                                </ButtonLink>
                                            </Stack>
                                        </HelpPopover>
                                    )}
                                </InlineGroup>
                                {id && (
                                    <InlineGroup>
                                        <ButtonLink
                                            id={"edit-card-" + id}
                                            size="sm"
                                            href={item.editHref}
                                            onClick={(event) =>
                                                open(event, {
                                                    action: "edit",
                                                    current: id,
                                                })
                                            }
                                            aria-label={"Edit " + name}
                                        >
                                            Edit
                                        </ButtonLink>
                                        <ButtonLink
                                            size="sm"
                                            variant="ghost"
                                            href={item.removeHref}
                                            onClick={(event) =>
                                                open(event, {
                                                    action: "remove",
                                                    current: id,
                                                })
                                            }
                                            aria-label={"Remove " + name}
                                        >
                                            Remove
                                        </ButtonLink>
                                    </InlineGroup>
                                )}
                            </SplitRow>
                            <ModelCard
                                card={item.card}
                                label={name + " model card"}
                                csrfToken={page.csrfToken}
                                frozen
                            />
                        </Stack>
                    );
                })}
            </div>
        </PageFrame>
    );
}
