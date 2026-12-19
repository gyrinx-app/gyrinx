import type { ComponentProps, FormEvent } from "react";
import { useQueryHref } from "../../runtime/useQueryHref";
import { EntryText, type Result } from "../../scenarios/BattleScenario";
import { SaveScenario } from "../../scenarios/SaveScenario";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    FieldErrorSummary,
    FormActions,
    FormSection,
    Icon,
    InlineGroup,
    Link,
    PageFrame,
    SectionHeading,
    StatusText,
    Text,
    showSuccessToast,
} from "../../ui";
import { Die } from "../../ui/RollResult";
import { Share } from "../../ui/Share";
import { ScenarioDialog, type ScenarioDialogProps } from "./ScenarioDialog";
import { ScenarioPicks, type ScenarioPicksProps } from "./ScenarioPicks";
import { ScenarioReroll, type ScenarioRerollProps } from "./ScenarioReroll";
import { useScenarioPage } from "./useScenarioPage";

export type ScenarioPage = {
    href: string;
    generatorUrl: string;
    campaign: { name: string; href: string; listHref: string } | null;
    connection: Record<string, string>;
    picks: ScenarioPicksProps;
    queryKeys: string[];
    results: (Result & { rerollUrl: string })[];
    wrong: boolean;
    shareUrl: string;
    printUrl: string;
    connectUrl: string;
    recordUrl: string;
    saveUrl: string;
    dialog: ScenarioDialogProps | null;
    reroll: ScenarioRerollProps | null;
};

function Option({
    href,
    queryKeys,
    onOpen,
    ...props
}: ComponentProps<typeof ButtonLink> & {
    href: string;
    queryKeys: string[];
    onOpen?: (href: string) => void;
}) {
    const url = useQueryHref(href, queryKeys);
    return (
        <ButtonLink
            {...props}
            href={url}
            onClick={(event) => {
                if (
                    !onOpen ||
                    event.button !== 0 ||
                    event.metaKey ||
                    event.ctrlKey ||
                    event.shiftKey ||
                    event.altKey
                )
                    return;
                event.preventDefault();
                event.currentTarget.focus({ preventScroll: true });
                onOpen(url);
            }}
        />
    );
}

function ComponentList({
    page,
    open,
}: {
    page: ScenarioPage;
    open: (url: string, id: string) => void;
}) {
    return (
        <ol className="min-w-0 divide-y divide-box-border rounded-box border border-box-border">
            {page.results.map(({ key, heading, entry, rerollUrl }) => {
                const id = "reroll-" + key;
                return (
                    <li key={key} className="space-y-3 p-4 wrap-anywhere">
                        <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                                <InlineGroup>
                                    <Text as="span" variant="caption">
                                        {heading}
                                    </Text>
                                    {rerollUrl && (
                                        <Option
                                            id={id}
                                            href={rerollUrl}
                                            queryKeys={page.queryKeys}
                                            variant="text"
                                            size="sm"
                                            aria-label={"Reroll " + heading}
                                            onOpen={(url) => open(url, id)}
                                        >
                                            Reroll
                                        </Option>
                                    )}
                                </InlineGroup>
                                <SectionHeading level={3}>
                                    {entry.name}
                                </SectionHeading>
                            </div>
                            <Die value={entry.roll} compact />
                        </div>
                        <p className="max-w-prose">
                            <EntryText entry={entry} />
                        </p>
                        {entry.image && (
                            <img
                                src={entry.image}
                                alt={entry.imageAlt || entry.name}
                                className="w-full max-w-md rounded border border-box-border"
                            />
                        )}
                    </li>
                );
            })}
        </ol>
    );
}

export function ScenarioGenerator({
    onNavigate,
    ...initial
}: ScenarioPage & { onNavigate?: (href: string) => void }) {
    const state = useScenarioPage(initial);
    const {
        page,
        loading,
        errors,
        error,
        log,
        attachment,
        connected,
        open,
        read,
        dismiss,
    } = state;
    const { campaign, dialog, reroll, results, queryKeys } = page;
    const generated = results.length > 0;
    const count = Object.entries(errors)
        .filter(([key]) => key !== "__all__")
        .reduce((total, [, items]) => total + items.length, 0);
    const share = {
        url: page.shareUrl,
        queryKeys,
        message: "Scenario link copied.",
    };
    function generate(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        const params = new URLSearchParams();
        for (const [key, value] of fields) params.set(key, String(value));
        params.set("generate", "1");
        void read(
            page.generatorUrl + "?" + params.toString(),
            "generate",
            "scenario",
        );
    }
    if (state.lost)
        return (
            <PageFrame breadcrumb={null} title="Generate a scenario">
                <FieldErrorSummary
                    aria-label="Scenario errors"
                    messages={[[error]]}
                />
                <ButtonLink href={location.href}>Reload scenario</ButtonLink>
            </PageFrame>
        );
    return (
        <PageFrame
            title="Generate a scenario"
            breadcrumb={
                campaign ? (
                    <Breadcrumbs
                        items={[
                            { label: "Campaigns", href: campaign.listHref },
                            { label: campaign.name, href: campaign.href },
                            { label: "Scenario" },
                        ]}
                    />
                ) : undefined
            }
            lead={
                campaign
                    ? `Roll or choose components for a battle in ${campaign.name}. You can share the result before saving it.`
                    : "Roll or choose components for a battle. Share the result or use it in a campaign."
            }
            trailing={
                generated ? (
                    <Share {...share} size="sm" variant="ghost" />
                ) : undefined
            }
        >
            <div
                className="grid items-start gap-6 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]"
                aria-busy={!!loading}
            >
                <form
                    id="scenario-components"
                    action={page.generatorUrl}
                    method="get"
                    onSubmit={generate}
                    className="min-w-0 scroll-mt-24 space-y-5"
                    data-busy="off"
                >
                    {Object.entries(page.connection).map(([key, value]) => (
                        <input
                            type="hidden"
                            name={key}
                            value={value}
                            key={key}
                        />
                    ))}
                    <fieldset disabled={!!loading} className="contents">
                        <FormSection
                            boxed
                            title="Scenario components"
                            description="Leave out any components you already have."
                        >
                            <ScenarioPicks
                                key={page.href}
                                {...page.picks}
                                errors={errors}
                                onChange={state.clear}
                            />
                        </FormSection>
                    </fieldset>
                    <div
                        className="border-t border-box-border pt-4"
                        id="scenario-errors"
                        tabIndex={-1}
                    >
                        <FormActions issueCount={count}>
                            {errors.__all__?.length > 0 && (
                                <FieldErrorSummary
                                    aria-label="Scenario errors"
                                    messages={[errors.__all__]}
                                />
                            )}
                            {error && !dialog && !reroll && (
                                <FieldErrorSummary
                                    aria-label="Scenario errors"
                                    messages={[[error]]}
                                />
                            )}
                            <InlineGroup>
                                {campaign && (
                                    <ButtonLink
                                        href={campaign.href}
                                        variant="ghost"
                                    >
                                        Cancel
                                    </ButtonLink>
                                )}
                                <Button
                                    type="submit"
                                    variant="success"
                                    busy={loading === "generate"}
                                    disabled={!!loading}
                                >
                                    {generated
                                        ? "Generate again"
                                        : "Generate scenario"}
                                </Button>
                            </InlineGroup>
                        </FormActions>
                    </div>
                </form>
                <section
                    id="scenario"
                    tabIndex={-1}
                    className="min-w-0 scroll-mt-24 space-y-4"
                    aria-labelledby="scenario-title"
                >
                    <SectionHeading id="scenario-title" level={2}>
                        Your scenario
                    </SectionHeading>
                    {page.wrong ? (
                        <FieldErrorSummary
                            aria-label="Scenario errors"
                            messages={[
                                [
                                    "This link names a component that is not on its table. Generate the scenario again.",
                                ],
                            ]}
                        />
                    ) : generated ? (
                        <>
                            <ComponentList page={page} open={open} />
                            {attachment && (
                                <StatusText>
                                    {attachment.message}{" "}
                                    <Link href={attachment.href}>
                                        {attachment.title}
                                    </Link>
                                </StatusText>
                            )}
                            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-box-border pt-4">
                                <Share
                                    key={page.shareUrl}
                                    {...share}
                                    label="Share result"
                                    size="sm"
                                    compact={false}
                                    variant="ghost"
                                />
                                <Option
                                    href={page.printUrl}
                                    queryKeys={queryKeys}
                                    size="sm"
                                    variant="ghost"
                                >
                                    <InlineGroup>
                                        <Icon
                                            name="printer"
                                            className="size-4"
                                        />
                                        Print
                                    </InlineGroup>
                                </Option>
                                {page.saveUrl && (
                                    <Option
                                        id="save-log"
                                        href={page.saveUrl}
                                        queryKeys={queryKeys}
                                        variant="default"
                                        onOpen={(url) =>
                                            open(url, "save-log", "log")
                                        }
                                    >
                                        Save to log
                                    </Option>
                                )}
                                {page.connectUrl && (
                                    <Option
                                        id="connect-battle"
                                        href={page.connectUrl}
                                        queryKeys={queryKeys}
                                        variant="default"
                                        onOpen={(url) =>
                                            open(url, "connect-battle")
                                        }
                                    >
                                        Connect to battle
                                    </Option>
                                )}
                                {page.recordUrl && (
                                    <Option
                                        id="record-battle"
                                        href={page.recordUrl}
                                        queryKeys={campaign ? [] : queryKeys}
                                        variant="primary"
                                        onOpen={
                                            campaign
                                                ? undefined
                                                : (url) =>
                                                      open(url, "record-battle")
                                        }
                                    >
                                        {campaign
                                            ? "Record a battle"
                                            : "Create a battle"}
                                    </Option>
                                )}
                            </div>
                        </>
                    ) : (
                        <Text variant="muted">
                            Choose what to roll, then generate the scenario. It
                            appears here.
                        </Text>
                    )}
                </section>
            </div>
            {dialog && (
                <ScenarioDialog
                    key={dialog.requestKey}
                    page={dialog}
                    loading={!!loading}
                    error={error}
                    onChoose={(url) => void read(url, "choose")}
                    onConnected={connected}
                    onDismiss={dismiss}
                    onNavigate={onNavigate}
                />
            )}
            {reroll && (
                <ScenarioReroll
                    page={reroll}
                    errors={state.rerollErrors}
                    onChange={state.clear}
                    loading={!!loading}
                    error={error}
                    onDismiss={dismiss}
                    onReroll={(url) =>
                        void read(
                            url,
                            "reroll",
                            "reroll-" +
                                Object.fromEntries(reroll.fields).reroll,
                        )
                    }
                />
            )}
            {log && (
                <SaveScenario
                    key={log.requestKey}
                    {...log}
                    onDismiss={dismiss}
                    onReview={() => {
                        dismiss();
                        open(log.reviewUrl, "save-log", "log");
                    }}
                    onSaved={(message) => {
                        dismiss();
                        showSuccessToast(message);
                    }}
                />
            )}
        </PageFrame>
    );
}
