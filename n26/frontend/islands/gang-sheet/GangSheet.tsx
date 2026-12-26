import { CardManager } from "./CardManager";
import { StashDialog } from "./StashDialog";
import type { ReactNode } from "react";
import { CampaignLabelPicker } from "../../ui/CampaignLabelPicker";
import { CounterAdjustment } from "../../ui/CounterAdjustment";
import { useDetails } from "./useDetails";
import {
    Card,
    SectionHeading,
    SheetMember,
    SectionNav,
    Text,
    ActionLinks,
    ActionMenu,
    Link,
    Breadcrumbs,
    Button,
    ButtonGroup,
    ButtonLink,
    CardControlsContext,
    ColorSwatch,
    Dialog,
    FlairName,
    FormActions,
    GangFigures,
    PageFrame,
    QuickSwitcher,
    UserLink,
} from "../../ui";
import { FoundingMark } from "../../ui/ModelCard";
import { Share } from "../../ui/Share";
import { StatusDialog } from "../../ui/StatusDialog";
import { Sidebar } from "./Sidebar";
import { ConfirmAction } from "./Decision";
import { Notices } from "./Notices";
import { CampaignBlock, Details } from "./Details";
import { ChoiceHost } from "../../choices/useChoicePicker";
import { useSheet } from "./useSheet";
import type { Sheet } from "./sheet";

function Heading({ sheet, children }: { sheet: Sheet; children: ReactNode }) {
    const { campaign } = sheet;
    return (
        <PageFrame
            className="n26-section-page n26-gang-sheet @container/sheet flex flex-col gap-4"
            title={sheet.name}
            mark={sheet.colour && <ColorSwatch color={sheet.colour} />}
            trailing={sheet.switcher && <QuickSwitcher {...sheet.switcher} />}
            lead={
                <span>
                    <FlairName
                        name={sheet.gangType}
                        artwork={sheet.artwork}
                        tone="ink"
                    />
                    {campaign && (
                        <>
                            {" "}
                            <span aria-hidden="true">·</span>{" "}
                            {campaign.href ? (
                                <Link href={campaign.href} underline="always">
                                    {campaign.name}
                                </Link>
                            ) : (
                                campaign.name
                            )}
                        </>
                    )}
                </span>
            }
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(sheet.owner
                            ? [{ label: <UserLink {...sheet.owner} wrap /> }]
                            : []),
                        { label: sheet.name },
                    ]}
                />
            }
            breadcrumbActions={
                <Share
                    url={sheet.href}
                    message="Link copied."
                    label="Share"
                    size="xs"
                    variant="ghost"
                    compact
                />
            }
            actions={<GangFigures data={sheet.figures} />}
        >
            {children}
        </PageFrame>
    );
}

// The browser can anchor to markup that React is about to replace. Keep the
// incoming scroll position through the first layout, then resume normal anchoring.
function preservePosition(layout: HTMLDivElement | null) {
    if (!layout) return;
    layout.style.overflowAnchor = "none";
    const frame = requestAnimationFrame(() => {
        layout.style.removeProperty("overflow-anchor");
    });
    return () => cancelAnimationFrame(frame);
}

function OpenWork({ sheet }: { sheet: Sheet }) {
    const { activities, campaign } = sheet;
    if (!activities?.visit && !activities?.founding && !campaign?.sequence)
        return null;
    return (
        <Text
            as="div"
            variant="small"
            className={campaign?.sequence ? undefined : "n26-roster-shortcuts"}
        >
            <ActionLinks>
                {activities?.founding && (
                    <Link href="#roster-activities">
                        <span className="inline-flex items-center gap-1">
                            <FoundingMark />
                            {activities.founding.title}
                        </span>
                    </Link>
                )}
                {activities?.visit && (
                    <Link href={activities.visit.href}>
                        Manage Trading Post visit
                    </Link>
                )}
                {campaign?.sequence && (
                    <Link href="#post-cycle">Post-cycle sequence</Link>
                )}
            </ActionLinks>
        </Text>
    );
}

function Sections({ sheet }: { sheet: Sheet }) {
    const items = [{ id: "roster", label: "Roster" }];
    if (sheet.details.length) items.push({ id: "gang-details", label: "Info" });
    items.push({ id: "roster-stash", label: "Stash" });
    if (sheet.activities)
        items.push({ id: "roster-activities", label: "Actions" });
    if (sheet.campaign)
        items.push({ id: "n26-campaign-state", label: "Campaign" });
    return (
        <SectionNav
            label="Gang sections"
            items={items}
            className="n26-roster-shortcuts"
        />
    );
}

function Hire({ sheet }: { sheet: Sheet }) {
    return sheet.links.hire ? (
        <ButtonLink size="sm" variant="primary" href={sheet.links.hire}>
            Hire Fighters
        </ButtonLink>
    ) : null;
}

function EmptyRoster({ sheet }: { sheet: Sheet }) {
    return (
        <Card>
            <div className="flex flex-col items-start gap-3">
                <SectionHeading level={2}>No models yet</SectionHeading>
                {sheet.links.hire && (
                    <>
                        <Text variant="supporting">
                            Hire your first fighter to start the roster.
                        </Text>
                        <Hire sheet={sheet} />
                    </>
                )}
            </div>
        </Card>
    );
}

function Actions({ sheet, manage }: { sheet: Sheet; manage: () => void }) {
    const { links, menu } = sheet;
    return (
        <div className="n26-roster-actions">
            {sheet.members.length > 0 && <Hire sheet={sheet} />}
            <ButtonGroup>
                {sheet.layout?.href && sheet.layout.order.length > 0 && (
                    <Button size="sm" onClick={manage}>
                        Manage cards
                    </Button>
                )}
                {links.edit && (
                    <ButtonLink size="sm" variant="default" href={links.edit}>
                        Edit
                    </ButtonLink>
                )}
                {links.print && (
                    <ButtonLink size="sm" variant="default" href={links.print}>
                        Print
                    </ButtonLink>
                )}
                {menu ? (
                    <ActionMenu {...menu} />
                ) : (
                    <>
                        <ButtonLink
                            size="sm"
                            variant="default"
                            href={links.notes}
                        >
                            Notes
                        </ButtonLink>
                        <ButtonLink
                            size="sm"
                            variant="default"
                            href={links.lore}
                        >
                            Lore
                        </ButtonLink>
                    </>
                )}
            </ButtonGroup>
        </div>
    );
}

export function GangSheet({
    initial,
    panels = {},
    onReload,
}: {
    initial: Sheet;
    onReload?: () => void;
    panels?: Record<string, "lore" | "notes">;
}) {
    const {
        sheet,
        actions,
        controls,
        panel,
        dismiss,
        refresh,
        refreshing,
        choices,
    } = useSheet(initial, onReload);
    const details = useDetails(sheet, controls, actions);
    const campaign = sheet.campaign;
    const blocked = refreshing || !!details.job;
    const dead = sheet.members.findIndex(
        (m) => m.card.stored.status === "dead",
    );
    const roster = sheet.members.map((member) => (
        <SheetMember
            key={member.card.stored.id}
            member={member}
            linkHeader
            csrfToken={sheet.csrfToken}
            initialPanel={panels[member.card.stored.id]}
            openStatus={actions.openStatus}
            pending={actions.pending}
            frozen={blocked}
        />
    ));
    if (dead !== -1)
        roster.splice(
            dead,
            0,
            <Text
                as="div"
                variant="caption"
                key="dead"
                className="col-span-full flex items-center gap-3 py-2"
            >
                <span
                    className="h-px flex-1 bg-box-border"
                    aria-hidden="true"
                />
                <SectionHeading level={2} variant="strong">
                    Dead/Destroyed
                </SectionHeading>
                <span
                    className="h-px flex-1 bg-box-border"
                    aria-hidden="true"
                />
            </Text>,
        );
    return (
        <>
            {panel?.kind === "cards" && sheet.layout && (
                <CardManager
                    sheet={sheet}
                    layout={sheet.layout}
                    controls={controls}
                    dismiss={dismiss}
                />
            )}
            <ChoiceHost choices={choices}>
                <div
                    aria-busy={blocked}
                    inert={
                        refreshing || !!(details.job && !details.job.counter)
                    }
                    data-busy="off"
                >
                    <Heading sheet={sheet}>
                        <Notices sheet={sheet} controls={actions} />
                        <OpenWork sheet={sheet} />
                        <CardControlsContext.Provider
                            value={{
                                csrfToken: sheet.csrfToken,
                                frozen: blocked,
                                onChoiceVisibility: details.hide,
                            }}
                        >
                            <div
                                id="roster-controls"
                                data-choice-fallback=""
                                tabIndex={-1}
                                className="flex min-w-0 flex-wrap items-center justify-between gap-2"
                            >
                                <Actions
                                    sheet={sheet}
                                    manage={() => actions.decide("cards")}
                                />
                            </div>
                            <Sections sheet={sheet} />
                            <a
                                className="n26-skip-management"
                                href="#gang-management"
                            >
                                Skip to gang management
                            </a>
                            <div
                                className="n26-sheet-layout"
                                ref={preservePosition}
                            >
                                <section
                                    id="roster"
                                    tabIndex={-1}
                                    aria-label="Roster"
                                    className="n26-roster-grid"
                                >
                                    {roster.length ? (
                                        roster
                                    ) : (
                                        <EmptyRoster sheet={sheet} />
                                    )}
                                </section>
                                <aside
                                    id="gang-management"
                                    tabIndex={-1}
                                    className="n26-sheet-management"
                                    aria-label="Gang management"
                                >
                                    <Details
                                        rows={sheet.details}
                                        controls={details.controls}
                                    />
                                    <Sidebar sheet={sheet} controls={actions} />
                                    {campaign && (
                                        <CampaignBlock
                                            campaign={campaign}
                                            controls={details.controls}
                                        />
                                    )}
                                </aside>
                            </div>
                        </CardControlsContext.Provider>
                    </Heading>
                </div>
            </ChoiceHost>
            {details.dialog}
            {panel?.kind === "label" && (
                <CampaignLabelPicker
                    page={panel.page}
                    onDismiss={dismiss}
                    onFrozen={controls.onFrozen}
                    onUpdated={(_table, notice) => {
                        controls.onSaved(notice);
                        return true;
                    }}
                    reviewTarget={() => controls.review}
                />
            )}
            {panel?.kind === "counter" && (
                <CounterAdjustment
                    {...panel.page}
                    sheet={controls}
                    dismiss={dismiss}
                    onSaved={() => controls.onSaved("")}
                />
            )}

            {panel?.kind === "stash" && sheet.commands && (
                <StashDialog
                    key={panel.data.requestKey}
                    data={panel.data}
                    sheet={sheet}
                    csrfToken={panel.csrfToken}
                    controls={controls}
                    onDismiss={dismiss}
                />
            )}
            {panel?.kind === "status" && (
                <StatusDialog
                    {...panel.confirmation}
                    key={panel.confirmation.data.action}
                    sheet={panel.standalone ? undefined : controls}
                    onDismiss={
                        panel.confirmation.cancelUrl === sheet.href
                            ? dismiss
                            : () =>
                                  location.assign(panel.confirmation.cancelUrl)
                    }
                />
            )}
            {panel?.kind === "action" && (
                <ConfirmAction
                    sheet={sheet}
                    decision={panel.decision}
                    controls={controls}
                    dismiss={dismiss}
                />
            )}
            {(panel?.kind === "changed" || panel?.kind === "failed") && (
                <Dialog
                    title={
                        panel.kind === "failed" && panel.saved
                            ? "Saved. Roster unavailable"
                            : panel.kind === "changed" && panel.equipment
                              ? "Review equipment"
                              : "Review the roster"
                    }
                    lead={
                        panel.kind === "failed"
                            ? panel.saved
                                ? "The change was saved. Load the roster again to see it."
                                : "The roster could not be loaded. Check your connection and try again."
                            : panel.message
                    }
                    pending={panel.kind === "failed"}
                    onDismiss={dismiss}
                    onSubmit={(event) => {
                        event.preventDefault();
                        if (panel.kind === "changed" && panel.equipment) {
                            window.location.assign(sheet.links.equip);
                            return;
                        }
                        void refresh(panel.kind === "failed" && panel.saved);
                    }}
                >
                    <FormActions>
                        {panel.kind === "changed" && !panel.unreadable && (
                            <Button variant="ghost" onClick={dismiss}>
                                Cancel
                            </Button>
                        )}
                        <Button type="submit">
                            {panel.kind === "failed"
                                ? "Retry loading"
                                : panel.unreadable
                                  ? "Clear and review"
                                  : panel.equipment
                                    ? "Review in Equip"
                                    : "Review roster"}
                        </Button>
                    </FormActions>
                </Dialog>
            )}
        </>
    );
}
