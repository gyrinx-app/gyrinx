import { fieldErrors } from "../../http/command";
import {
    Dialog,
    Field,
    FieldErrors,
    FormSection,
    NativeSelect,
    StatusText,
    Text,
    useWorkflowForm,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";

export type ScenarioDialogProps = {
    mode: "save" | "record";
    action: string;
    cancelUrl: string;
    selectionUrl: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    rolls: Record<string, number | string>;
    campaigns: { value: string; label: string }[];
    campaign: string;
    fixedCampaign: boolean;
    battles: {
        value: string;
        label: string;
        revision: number;
        hasScenario: boolean;
        components: string[];
    }[];
    battle: string;
    revision: number | string | null;
    errors: Record<string, string[]>;
};

export type Attachment = { href: string; title: string; message: string };

function localUrl(href: unknown): href is string {
    return (
        typeof href === "string" &&
        href.startsWith("/") &&
        new URL(href, location.href).origin === location.origin
    );
}

export function ScenarioDialog({
    page,
    loading,
    error,
    onChoose,
    onDismiss,
    onConnected,
    onNavigate,
}: {
    page: ScenarioDialogProps;
    loading: boolean;
    error: string;
    onChoose: (url: string) => void;
    onDismiss: () => void;
    onConnected: (attachment: Attachment) => void;
    onNavigate?: (href: string) => void;
}) {
    const connecting = page.mode === "save";
    const form = useWorkflowForm({
        values: {
            request_key: page.requestKey,
            campaign: page.campaign,
            battle: page.battle,
            revision: String(page.revision ?? ""),
        },
        errors: page.errors,
        commandHref: page.action,
        csrfToken: page.csrfToken,
        recoveryKey: page.recoveryKey,
        onNavigate,
        interpret(status, data) {
            if (status === 200) {
                if (!connecting && localUrl(data.nextUrl))
                    return { kind: "saved", nextUrl: data.nextUrl };
                if (
                    connecting &&
                    data.requestKey === form.values.request_key &&
                    localUrl(data.battleUrl) &&
                    typeof data.message === "string" &&
                    typeof data.battleTitle === "string"
                ) {
                    onConnected({
                        href: data.battleUrl,
                        title: data.battleTitle,
                        message: data.message,
                    });
                    return { kind: "updated" };
                }
            }
            if (status === 409 && fieldErrors(data.errors))
                return { kind: "conflict", errors: data.errors };
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const { values, setValues, errors } = form;
    const selected = page.battles.find((b) => b.value === values.battle);
    const campaign = page.campaigns.find((c) => c.value === values.campaign);
    const hasBattleField = connecting && !!values.campaign;
    const empty = hasBattleField && !page.battles.length;
    function choose(campaign: string, battle = "") {
        const url = new URL(page.selectionUrl, location.href);
        if (campaign && !page.fixedCampaign)
            url.searchParams.set("campaign", campaign);
        if (battle) url.searchParams.set("battle", battle);
        onChoose(url.pathname + url.search + url.hash);
    }

    function chooseCampaign(value: string) {
        form.clearFieldError("campaign");
        if (!connecting) {
            setValues({ ...values, campaign: value });
            return;
        }
        choose(value);
    }
    return (
        <Dialog
            title={connecting ? "Connect to battle" : "Create a battle"}
            lead={
                connecting
                    ? "Choose the battle that will use these components."
                    : "Choose a campaign. You can review the battle before saving."
            }
            onDismiss={onDismiss}
            onSubmit={(event) => {
                if (loading) {
                    event.preventDefault();
                    return;
                }
                void form.save(event);
            }}
            pending={form.pending}
            formProps={{
                method: "post",
                action: page.action,
                noValidate: true,
            }}
            footer={
                <CommandActions
                    workflow={form}
                    cancelUrl={page.cancelUrl}
                    onDismiss={onDismiss}
                    inlineFields={[
                        ...(!page.fixedCampaign ? ["campaign"] : []),
                        ...(hasBattleField ? ["battle"] : []),
                    ]}
                    submitDisabled={loading || (empty && !form.uncertain)}
                    onReview={
                        form.conflicted
                            ? () =>
                                  form.review(() =>
                                      choose(values.campaign, values.battle),
                                  )
                            : undefined
                    }
                    submitLabel={
                        form.conflicted
                            ? "Review battles"
                            : form.uncertain
                              ? "Retry save"
                              : connecting
                                ? "Connect scenario"
                                : "Continue"
                    }
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={page.csrfToken}
            />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <input type="hidden" name="revision" value={values.revision} />
            {Object.entries(page.rolls).map(([key, value]) => (
                <input key={key} type="hidden" name={key} value={value} />
            ))}
            <fieldset disabled={form.frozen || loading} className="contents">
                <FormSection boxed>
                    {page.fixedCampaign ? (
                        <>
                            <input
                                type="hidden"
                                name="campaign"
                                value={values.campaign}
                            />
                            <Text variant="strong">{campaign?.label}</Text>
                        </>
                    ) : (
                        <Field
                            label="Campaign *"
                            htmlFor="scenario-campaign"
                            errors={errors.campaign}
                        >
                            <NativeSelect
                                id="scenario-campaign"
                                name="campaign"
                                required
                                value={values.campaign}
                                onChange={(e) => chooseCampaign(e.target.value)}
                            >
                                <option value="">Select a campaign</option>
                                {page.campaigns.map((c) => (
                                    <option key={c.value} value={c.value}>
                                        {c.label}
                                    </option>
                                ))}
                            </NativeSelect>
                        </Field>
                    )}
                    {loading && <StatusText>Loading battles…</StatusText>}
                    {error && <FieldErrors errors={[error]} />}
                    {hasBattleField ? (
                        <Field
                            label="Battle *"
                            htmlFor="scenario-battle"
                            errors={errors.battle}
                            description={
                                empty
                                    ? "No battles are available in this campaign."
                                    : selected?.hasScenario
                                      ? selected.components.length
                                          ? "This will replace the current scenario (" +
                                            selected.components.join(", ") +
                                            ")."
                                          : "Connecting replaces this battle’s generated scenario."
                                      : undefined
                            }
                        >
                            <NativeSelect
                                id="scenario-battle"
                                name="battle"
                                required
                                value={values.battle}
                                disabled={empty}
                                onChange={(e) => {
                                    const value = e.target.value;
                                    form.clearFieldError("battle");
                                    setValues({
                                        ...values,
                                        battle: value,
                                        revision: String(
                                            page.battles.find(
                                                (b) => b.value === value,
                                            )?.revision ?? "",
                                        ),
                                    });
                                }}
                            >
                                <option value="">Select a battle</option>
                                {page.battles.map((b) => (
                                    <option key={b.value} value={b.value}>
                                        {b.label}
                                    </option>
                                ))}
                            </NativeSelect>
                        </Field>
                    ) : (
                        <input type="hidden" name="battle" value="" />
                    )}
                </FormSection>
            </fieldset>
        </Dialog>
    );
}
