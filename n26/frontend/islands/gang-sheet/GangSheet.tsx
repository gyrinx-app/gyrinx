import { StashDialog } from "./StashDialog";
import type { ReactNode } from "react";
import { CampaignLabelPicker } from "../../ui/CampaignLabelPicker";
import { CounterAdjustment } from "../../ui/CounterAdjustment";
import { useDetails } from "./useDetails";
import {
    SectionHeading,
    Text,
    ActionMenu,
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
import { Share } from "../../ui/Share";
import { StatusDialog } from "../../ui/StatusDialog";
import { Sidebar } from "./Sidebar";
import { ConfirmAction } from "./Decision";
import { Notices } from "./Notices";
import { CampaignBlock, Details } from "./Details";
import { ChoiceHost } from "../../choices/useChoicePicker";
import { useSheet } from "./useSheet";
import { SheetMember } from "./SheetMember";
import type { Sheet } from "./sheet";

function Heading({ sheet, children }: { sheet: Sheet; children: ReactNode }) {
    return (
        <PageFrame
            className="flex flex-col gap-4"
            title={
                <>
                    {sheet.colour && <ColorSwatch color={sheet.colour} />}
                    {sheet.name}
                </>
            }
            trailing={sheet.switcher && <QuickSwitcher {...sheet.switcher} />}
            lead={<FlairName name={sheet.gangType} artwork={sheet.artwork} />}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(sheet.owner
                            ? [{ label: <UserLink {...sheet.owner} /> }]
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

function Actions({ sheet }: { sheet: Sheet }) {
    const { links, menu } = sheet;
    return (
        <div className="flex flex-wrap items-center justify-end gap-2 md:ml-auto md:shrink-0">
            {links.hire && (
                <ButtonLink size="sm" variant="primary" href={links.hire}>
                    Hire Fighters
                </ButtonLink>
            )}
            <ButtonGroup>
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
    const compact =
        campaign &&
        !campaign.cycle &&
        !campaign.rows.length &&
        !campaign.boons.length &&
        !campaign.sequence;
    const state = campaign && (
        <CampaignBlock campaign={campaign} controls={details.controls} />
    );
    const sidebar = <Sidebar sheet={sheet} controls={actions} />;
    const blocked = refreshing || !!details.job;
    const dead = sheet.members.findIndex(
        (m) => m.card.stored.status === "dead",
    );
    const roster = sheet.members.map((member) => (
        <SheetMember
            key={member.card.stored.id}
            member={member}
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
                                className="flex flex-col gap-4 md:flex-row md:flex-wrap md:items-center md:justify-between"
                            >
                                <Details
                                    rows={sheet.details}
                                    controls={details.controls}
                                />
                                <Actions sheet={sheet} />
                            </div>
                            <div className="n26-roster-grid grid auto-rows-min grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                                {compact ? (
                                    <div className="flex min-w-0 flex-col gap-4">
                                        <div>{state}</div>
                                        {sidebar}
                                    </div>
                                ) : (
                                    <>
                                        {state}
                                        {sidebar}
                                    </>
                                )}
                                {roster}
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
