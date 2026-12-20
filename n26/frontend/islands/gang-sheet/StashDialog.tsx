import { useLayoutEffect, useRef } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    Dialog,
    FormActions,
    InlineError,
    InlineGroup,
    StatusText,
    Text,
    useWorkflowForm,
} from "../../ui";
import {
    EquipmentDestination,
    SaleAccessories,
} from "../../ui/EquipmentDecisions";
import type { StashConfirmation } from "./stash";
import type { Sheet } from "./sheet";

export function StashDialog({
    data,
    sheet,
    csrfToken,
    onDismiss,
    controls,
}: {
    data: StashConfirmation;
    sheet: Sheet;
    csrfToken: string;
    onDismiss: () => void;
    controls: {
        recoveryKey: string;
        onSaved: (message: string) => void;
        onFrozen: (value: boolean) => void;
        review: () => void;
    };
}) {
    const message = useRef("");
    const element = useRef<HTMLFormElement>(null);
    const weapon = data.destination === "weapon";
    const field = weapon ? "weapon" : "miniature";
    const form = useWorkflowForm({
        values: {
            request_key: data.requestKey,
            revision: data.revision,
            action: data.kind,
            assignment: data.assignment,
            to: data.destination,
            miniature: "",
            weapon: "",
            accessories: data.sale ? "stash" : "",
        },
        errors: {},
        commandHref: sheet.commands!.stash,
        csrfToken,
        recoveryKey: controls.recoveryKey,
        rejectedDraftScope: data.revision,
        interpret(status, response) {
            if (
                status === 200 &&
                response.requestKey === form.values.request_key &&
                typeof response.message === "string" &&
                typeof response.replay === "boolean"
            ) {
                message.current = response.message;
                return { kind: "completed" };
            }
            if (
                status === 409 &&
                response.code === "sheet_changed" &&
                typeof response.error === "string"
            ) {
                return { kind: "conflict", errors: { form: [response.error] } };
            }
            if (status === 422 && fieldErrors(response.errors)) {
                return { kind: "invalid", errors: response.errors };
            }
            return null;
        },
        onComplete: () => controls.onSaved(message.current),
    });
    const { onFrozen } = controls;
    useLayoutEffect(() => {
        onFrozen(form.frozen);
    }, [onFrozen, form.frozen]);
    useLayoutEffect(() => {
        element.current
            ?.querySelector('[aria-invalid="true"]')
            ?.scrollIntoView?.({ block: "nearest" });
    }, [form.errors]);
    function choose(
        name: "miniature" | "weapon" | "accessories",
        value: string,
    ) {
        if (form.notice) form.clearFeedback();
        else form.clearFieldError(name);
        form.setValues((previous) => ({ ...previous, [name]: value }));
    }
    const selected = data.choices.find(
        (choice) => choice.pk === form.values[field],
    );
    const error =
        form.notice || form.errors.form?.[0] || form.errors.__all__?.[0];
    const issues = [field, "accessories"].filter(
        (name) => form.errors[name]?.length,
    ).length;
    const extra = data.attached.join(", ");
    const login = new URL(sheet.signInHref, location.href);
    login.searchParams.set("next", location.pathname + location.search);
    return (
        <Dialog
            title={data.title}
            lead={data.lead}
            onDismiss={onDismiss}
            pending={form.frozen}
            formProps={{
                ref: element,
                method: "post",
                action: sheet.commands!.stash,
            }}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending || !data.submit) return;
                if (form.conflicted) {
                    form.review(controls.review);
                    return;
                }
                void form.submit(
                    new URLSearchParams(form.values),
                    new URLSearchParams({ stash: JSON.stringify(data) }),
                );
            }}
            footer={
                <>
                    {error && <InlineError>{error}</InlineError>}
                    <FormActions issueCount={issues} issueRef={form.summary}>
                        <InlineGroup>
                            <Button
                                variant="ghost"
                                disabled={form.frozen}
                                onClick={onDismiss}
                            >
                                {data.submit ? "Cancel" : "Close"}
                            </Button>
                            {data.submit && (
                                <Button
                                    type="submit"
                                    busy={form.pending}
                                    variant={
                                        form.conflicted ||
                                        data.kind === "reassign"
                                            ? "primary"
                                            : "danger"
                                    }
                                >
                                    {form.conflicted
                                        ? "Review roster"
                                        : form.uncertain
                                          ? "Retry save"
                                          : data.submit}
                                </Button>
                            )}
                        </InlineGroup>
                    </FormActions>
                </>
            }
        >
            {Object.entries(form.values).map(([name, value]) => (
                <input key={name} type="hidden" name={name} value={value} />
            ))}
            {extra && extra !== data.sale?.keepable && (
                <Text as="p" variant="small">
                    Includes {extra}.
                </Text>
            )}
            {data.sale && (
                <SaleAccessories
                    sale={data.sale}
                    value={form.values.accessories}
                    disabled={form.frozen}
                    errors={form.errors.accessories}
                    onChange={(value) => choose("accessories", value)}
                />
            )}
            {data.destination && data.choices.length > 0 && (
                <EquipmentDestination
                    label={weapon ? "Weapon" : "Model"}
                    prompt={weapon ? "Choose a weapon" : "Choose a model"}
                    choices={data.choices}
                    value={form.values[field]}
                    errors={form.errors[field]}
                    disabled={form.frozen}
                    onChange={(value) => choose(field, value)}
                />
            )}
            {selected?.dead && (
                <StatusText variant="small">
                    Equipment on this model does not count towards the gang’s
                    rating.
                </StatusText>
            )}
            {!form.conflicted && (form.uncertain || form.notice) && (
                <InlineGroup>
                    {[
                        ["Reload page", location.href],
                        ["Sign in again", login.href],
                    ].map(([label, href]) => (
                        <Button
                            key={label}
                            size="sm"
                            disabled={form.pending}
                            onClick={() => {
                                if (element.current)
                                    form.recoverAt(href, element.current);
                            }}
                        >
                            {label}
                        </Button>
                    ))}
                </InlineGroup>
            )}
        </Dialog>
    );
}
