import { useEffect, useRef, useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    Alert,
    Button,
    ButtonLink,
    ColorSwatch,
    Dialog,
    FormActions,
    FormSection,
    RadioCard,
    RadioCards,
    StatusText,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import type { CampaignGangsProps, LabelColumn } from "./table";

type Option = {
    name: string;
    key: string;
    current: boolean;
    control: "choose" | "remove" | "both" | "";
    remark: string;
    summary: string;
};
type LabelPage = {
    title: string;
    gangName: string;
    action: string;
    commandHref: string;
    csrfToken: string;
    requestKey: string;
    revision: string;
    recoveryKey: string;
    back: string;
    offer: { takesSeveral: boolean; groups: { options: Option[] }[] };
};
type Editor = {
    href: string;
    focusId: string;
    column: LabelColumn;
    onPending: (value: boolean) => void;
    onDismiss: () => void;
    onUpdated: (table: CampaignGangsProps, notice: string) => void;
};

export function LabelEditor(props: Editor) {
    const [page, setPage] = useState<LabelPage>();
    const [failed, setFailed] = useState(false);
    useEffect(() => {
        const controller = new AbortController();
        const url = new URL(props.href, location.href);
        url.searchParams.set("display", "table");
        async function read() {
            try {
                const response = await fetch(url.pathname + url.search, {
                    headers: { Accept: "application/json" },
                    redirect: "error",
                    cache: "no-store",
                    signal: controller.signal,
                });
                if (!response.ok) throw new Error();
                const data = await response.json();
                if (
                    !data?.requestKey ||
                    !data.revision ||
                    !data.commandHref ||
                    data.back !== url.searchParams.get("return") ||
                    !Array.isArray(data.offer?.groups)
                )
                    throw new Error();
                if (!controller.signal.aborted) setPage(data);
            } catch {
                if (!controller.signal.aborted) setFailed(true);
            }
        }
        void read();
        return () => controller.abort();
    }, [props.href]);
    if (page) return <CampaignLabelPicker {...props} page={page} />;
    return (
        <Dialog
            title={props.column.label}
            returnFocusId={props.focusId}
            onDismiss={props.onDismiss}
            onSubmit={(event) => event.preventDefault()}
        >
            {failed ? (
                <Alert tone="warning" dismissible={false}>
                    Could not load this label. It may have changed.
                </Alert>
            ) : (
                <StatusText>Loading label…</StatusText>
            )}
            <FormActions>
                <Button variant="ghost" onClick={props.onDismiss}>
                    Cancel
                </Button>
                {failed && (
                    <ButtonLink
                        variant="primary"
                        href={new URL(
                            props.href,
                            location.href,
                        ).searchParams.get("return")!}
                    >
                        Review campaign
                    </ButtonLink>
                )}
            </FormActions>
        </Dialog>
    );
}

function tableFor(value: unknown, back: string): value is CampaignGangsProps {
    const table = value as CampaignGangsProps | undefined;
    return (
        !!table?.href &&
        new URL(table.href, location.href).pathname ===
            new URL(back, location.href).pathname &&
        Array.isArray(table.gangs) &&
        Array.isArray(table.counters) &&
        Array.isArray(table.labels)
    );
}

function CampaignLabelPicker({
    page,
    onDismiss,
    onPending,
    onUpdated,
    column,
    focusId,
}: Editor & { page: LabelPage }) {
    const several = page.offer.takesSeveral;
    const options = page.offer.groups.flatMap((group) => group.options);
    const current = several
        ? ""
        : (options.find((option) => option.current)?.key ?? "");
    const latest = useRef<CampaignGangsProps>(undefined);
    const workflow = useWorkflowForm({
        values: {
            request_key: page.requestKey,
            revision: page.revision,
            thing: current,
            act: "choose",
            returning: page.back,
        },
        errors: {},
        csrfToken: page.csrfToken,
        commandHref: page.commandHref,
        recoveryKey: page.recoveryKey,
        onPending,
        interpret(status, data): WorkflowResult | null {
            if (
                (status === 422 || status === 409) &&
                fieldErrors(data.errors)
            ) {
                if (status === 409 && tableFor(data.table, page.back))
                    latest.current = data.table;
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            }
            if (status !== 200) return null;
            if (
                data.requestKey === workflow.values.request_key &&
                tableFor(data.table, page.back) &&
                typeof data.notice === "string"
            ) {
                onUpdated(data.table, data.notice);
                return { kind: "updated" };
            }
            if (
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            return null;
        },
    });
    const values = workflow.values;
    function optionCard(item: Option, act: "choose" | "remove") {
        const prefix = act === "remove" ? "Remove " : several ? "Add " : "";
        const colour = column.colours[item.name];
        return (
            <RadioCard
                key={act + item.key}
                name="thing"
                value={item.key}
                label={prefix + item.name}
                description={item.remark || item.summary}
                flair={colour ? <ColorSwatch color={colour} /> : undefined}
                checked={values.thing === item.key && values.act === act}
                onChange={() => {
                    workflow.setValues({ ...values, thing: item.key, act });
                    workflow.clearFieldError("thing");
                }}
            />
        );
    }
    return (
        <Dialog
            title={"Edit " + page.title}
            lead={page.gangName}
            onDismiss={onDismiss}
            returnFocusId={focusId}
            pending={workflow.pending}
            onSubmit={workflow.save}
            formProps={{
                method: "post",
                action: page.action,
                noValidate: true,
            }}
        >
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <input type="hidden" name="returning" value={values.returning} />
            <input type="hidden" name="revision" value={values.revision} />
            <input type="hidden" name="act" value={values.act} />
            <fieldset disabled={workflow.frozen} className="min-w-0">
                {values.revision !== page.revision ? (
                    <Alert tone="warning" dismissible={false}>
                        This label has changed. Retry to check the earlier save.
                    </Alert>
                ) : options.length ? (
                    <FormSection boxed>
                        <RadioCards
                            legend={
                                several ? "Choose a change" : "Choose an option"
                            }
                            errors={workflow.errors.thing}
                        >
                            {options.flatMap((item) =>
                                item.control === "both"
                                    ? [
                                          optionCard(item, "choose"),
                                          optionCard(item, "remove"),
                                      ]
                                    : [
                                          optionCard(
                                              item,
                                              item.control === "remove"
                                                  ? "remove"
                                                  : "choose",
                                          ),
                                      ],
                            )}
                        </RadioCards>
                    </FormSection>
                ) : (
                    <StatusText>This label has no options.</StatusText>
                )}
            </fieldset>
            <CommandActions
                workflow={workflow}
                inlineFields={["thing"]}
                cancelUrl={page.back}
                onDismiss={onDismiss}
                onReview={
                    workflow.conflicted
                        ? () =>
                              workflow.review(
                                  latest.current
                                      ? () =>
                                            onUpdated(
                                                latest.current!,
                                                "Check the latest choices before editing again.",
                                            )
                                      : page.back,
                              )
                        : undefined
                }
                submitLabel={
                    workflow.conflicted
                        ? "Review changes"
                        : workflow.uncertain
                          ? "Retry save"
                          : options.length
                            ? "Save"
                            : ""
                }
            />
        </Dialog>
    );
}
