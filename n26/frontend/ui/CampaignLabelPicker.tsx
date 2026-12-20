import { useEffect, useRef } from "react";
import { fieldErrors } from "../http/command";
import {
    Alert,
    ColorSwatch,
    Dialog,
    FormSection,
    RadioCard,
    RadioCards,
    StatusText,
    useWorkflowForm,
    type WorkflowResult,
} from "./index";
import { CommandActions } from "./CommandFormPage";

type Option = {
    name: string;
    key: string;
    current: boolean;
    control: "choose" | "remove" | "both" | "";
    remark: string;
    summary: string;
};
export type LabelPage = {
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

export function CampaignLabelPicker({
    page,
    onDismiss,
    onPending,
    onFrozen,
    onUpdated,
    reviewTarget,
    colours,
    focusId,
}: {
    page: LabelPage;
    onDismiss: () => void;
    onPending?: (busy: boolean) => void;
    onFrozen?: (busy: boolean) => void;
    onUpdated: (table: unknown, notice: string) => boolean;
    reviewTarget: (table: unknown) => string | (() => void);
    colours?: Record<string, string>;
    focusId?: string;
}) {
    const several = page.offer.takesSeveral;
    const options = page.offer.groups.flatMap((group) => group.options);
    const current = several
        ? ""
        : (options.find((option) => option.current)?.key ?? "");
    const latest = useRef<unknown>(undefined);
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
                if (status === 409) latest.current = data.table;
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            }
            if (status !== 200) return null;
            if (
                data.requestKey === workflow.values.request_key &&
                typeof data.notice === "string" &&
                onUpdated(data.table, data.notice)
            ) {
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
    useEffect(() => {
        onFrozen?.(workflow.frozen);
    }, [onFrozen, workflow.frozen]);
    const values = workflow.values;
    function optionCard(item: Option, act: "choose" | "remove") {
        const prefix = act === "remove" ? "Remove " : several ? "Add " : "";
        const colour = colours?.[item.name];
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
            pending={workflow.pending || !!(onFrozen && workflow.uncertain)}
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
                cancelUrl={onFrozen ? "" : page.back}
                onDismiss={
                    onFrozen && workflow.uncertain ? undefined : onDismiss
                }
                onReview={
                    workflow.conflicted
                        ? () => workflow.review(reviewTarget(latest.current))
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
