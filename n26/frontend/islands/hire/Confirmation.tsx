import { useId, useLayoutEffect, useRef, useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    ButtonLink,
    CheckboxCard,
    Dialog,
    Field,
    FieldErrorSummary,
    FormActions,
    FormSection,
    InlineGroup,
    Input,
    Stack,
    Text,
    useWorkflowForm,
    type GangFiguresData,
    LiveRegion,
    type WorkflowResult,
} from "../../ui";
import { linePayment, paymentRangeError } from "../../ui/equipmentPrice";
import type { HireDecision, HireProps, HireValues } from "./types";

function record(value: unknown): value is Record<string, unknown> {
    return !!value && typeof value === "object" && !Array.isArray(value);
}
function figures(value: unknown): value is GangFiguresData {
    if (!record(value) || !Array.isArray(value.items) || !record(value.roster))
        return false;
    const roster = value.roster;
    return (
        value.items.every(
            (item) =>
                record(item) &&
                [
                    item.short,
                    item.label,
                    item.value,
                    item.absent,
                    item.href,
                ].every((text) => typeof text === "string"),
        ) &&
        typeof roster.count === "number" &&
        Number.isFinite(roster.count) &&
        typeof roster.rating === "number" &&
        Number.isFinite(roster.rating) &&
        Array.isArray(roster.groups) &&
        roster.groups.every(
            (group) =>
                record(group) &&
                typeof group.profile === "string" &&
                typeof group.category === "string" &&
                typeof group.count === "number",
        ) &&
        Array.isArray(roster.models) &&
        roster.models.every(
            (model) =>
                record(model) &&
                typeof model.name === "string" &&
                typeof model.rating === "number",
        )
    );
}
function names(raw: string): string[] {
    try {
        const parsed: unknown = JSON.parse(raw);
        return Array.isArray(parsed) &&
            parsed.every((name) => typeof name === "string")
            ? parsed
            : [];
    } catch {
        return [];
    }
}

export function Confirmation(
    props: HireDecision &
        Pick<HireProps, "errors" | "confirmation"> & {
            onFigures: (data: GangFiguresData) => void;
            onNavigate?: (url: string) => void;
            onReload?: () => void;
            onSaved?: (message: string) => void;
            onDismiss?: () => void;
            onLeaving?: () => void;
            onFrozen?: (locked: boolean) => void;
            onReview?: (draft: HireValues) => void;
            reviewing?: boolean;
        },
) {
    const nameId = useId();
    const paidId = useId();
    const [equip, setEquip] = useState(false);
    const [nextUrl, setNextUrl] = useState("");
    const message = useRef("");
    const element = useRef<HTMLFormElement>(null);
    const form = useWorkflowForm({
        ...props,
        optionalRecoveryFields: ["review"],
        rejectedDraftScope: JSON.stringify([
            props.values.profile,
            props.values.selection,
        ]),
        interpret(status, data): WorkflowResult | null {
            if (status === 200 && typeof data.nextUrl === "string") {
                // Older interrupted hires have a destination but no inline result.
                const legacy =
                    form.recoveredSubmission &&
                    !form.recoveredSubmission.body.has("after");
                if (!legacy && data.requestKey !== form.values.request_key)
                    return null;
                if (data.nextUrl) {
                    const destination = new URL(data.nextUrl, location.href);
                    if (destination.origin === location.origin) {
                        props.onLeaving?.();
                        setNextUrl(data.nextUrl);
                        return { kind: "saved", nextUrl: data.nextUrl };
                    }
                } else if (
                    data.requestKey === form.values.request_key &&
                    typeof data.message === "string" &&
                    data.message &&
                    figures(data.figures)
                ) {
                    props.onFigures(data.figures);
                    message.current = data.message;
                    return { kind: "completed" };
                }
            }
            if (
                (status === 409 || status === 422) &&
                fieldErrors(data.errors) &&
                figures(data.figures)
            ) {
                props.onFigures(data.figures);
                if (status === 409)
                    return { kind: "conflict", errors: data.errors };
                return {
                    kind: "invalid",
                    errors: data.errors,
                    terminal: data.rejectedKey === form.values.request_key,
                };
            }
            return null;
        },
        onComplete: () => props.onSaved?.(message.current),
    });
    const { values, errors, pending, uncertain, conflicted, notice } = form;
    const frozen = form.frozen || !!nextUrl;
    const { onFrozen } = props;
    useLayoutEffect(() => {
        onFrozen?.(frozen);
    }, [frozen, onFrozen]);
    useLayoutEffect(() => {
        element.current
            ?.querySelector('[aria-invalid="true"]')
            ?.scrollIntoView?.({ block: "nearest" });
    }, [errors]);
    if (
        !props.confirmation &&
        !nextUrl &&
        !uncertain &&
        !(notice && values.profile)
    )
        return null;
    const quote = Number(values.quoted);
    const choices = names(values.choice_names);
    const profile = values.profile_name || "model";
    const amount = linePayment(values.paid.trim(), quote, "hire");
    const rateAtPaid = values.rate === "paid";
    const priceErrors =
        amount === null && !errors.paid?.length
            ? [paymentRangeError(quote)]
            : errors.paid;
    const difference =
        amount !== null && amount !== quote
            ? `${amount > quote ? "+" : "−"}${Math.abs(amount - quote)}¢`
            : "";
    const issues = ["name", "paid"].filter(
        (field) => errors[field]?.length,
    ).length;
    const otherErrors = Object.entries(errors)
        .filter(([field]) => field !== "name" && field !== "paid")
        .flatMap(([, messages]) => messages);

    function change(name: "name" | "paid" | "rate", value: string) {
        if (notice) form.clearFeedback();
        else form.clearFieldError(name);
        form.setValues((previous) => ({ ...previous, [name]: value }));
    }

    function cancel() {
        if (frozen) return;
        if (props.onDismiss) props.onDismiss();
        else (props.onNavigate ?? ((url) => location.assign(url)))(props.back);
    }
    return (
        <Dialog
            title={
                uncertain && !conflicted
                    ? `Confirm earlier hire: ${profile}`
                    : `Hire ${profile}`
            }
            lead={[`Quoted price ${quote}¢`, ...choices].join(" · ")}
            onSubmit={(event) => {
                event.preventDefault();
                if (pending || props.reviewing || nextUrl) return;
                if (conflicted) {
                    form.review(
                        props.onReview
                            ? () => props.onReview!(values)
                            : props.back,
                    );
                    return;
                }
                if (!uncertain && amount === null) return;
                const button = (event.nativeEvent as SubmitEvent).submitter;
                const equipment =
                    button instanceof HTMLButtonElement &&
                    button.value === "equip";
                setEquip(equipment);
                void form.submit(
                    new URLSearchParams({
                        ...values,
                        after: equipment ? "equip" : "another",
                    }),
                );
            }}
            pending={form.frozen}
            formProps={{
                ref: element,
                method: "post",
                action: props.action,
                noValidate: true,
            }}
            onDismiss={cancel}
            footer={
                nextUrl ? (
                    <FormActions>
                        <LiveRegion>Hire saved.</LiveRegion>
                        <ButtonLink variant="primary" href={nextUrl} autoFocus>
                            Continue
                        </ButtonLink>
                    </FormActions>
                ) : (
                    <Stack spacing="compact">
                        {(notice || otherErrors.length > 0) && (
                            <FieldErrorSummary
                                ref={form.summary}
                                aria-label="Hire errors"
                                messages={[otherErrors, notice]}
                            />
                        )}
                        <FormActions
                            issueCount={issues}
                            issueRef={form.summary}
                        >
                            <Button
                                variant="ghost"
                                size="sm"
                                disabled={frozen}
                                onClick={cancel}
                            >
                                Cancel
                            </Button>
                            {conflicted || uncertain ? (
                                <Button
                                    type="submit"
                                    size="sm"
                                    busy={pending || props.reviewing}
                                >
                                    {conflicted ? "Review hire" : "Retry hire"}
                                </Button>
                            ) : (
                                <InlineGroup>
                                    <Button
                                        type="submit"
                                        name="after"
                                        value="another"
                                        className="whitespace-normal!"
                                        size="sm"
                                        variant="success"
                                        disabled={pending || amount === null}
                                        busy={pending && !equip}
                                    >
                                        Hire &amp; add another
                                    </Button>
                                    <Button
                                        type="submit"
                                        name="after"
                                        value="equip"
                                        className="whitespace-normal!"
                                        size="sm"
                                        disabled={pending || amount === null}
                                        busy={pending && equip}
                                    >
                                        Hire &amp; equip
                                    </Button>
                                </InlineGroup>
                            )}
                        </FormActions>
                    </Stack>
                )
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {Object.entries(values)
                .filter(([field]) => field !== "name" && field !== "paid")
                .map(([field, value]) => (
                    <input
                        key={field}
                        type="hidden"
                        name={field}
                        value={value}
                    />
                ))}
            <Stack as="fieldset" disabled={frozen}>
                <Field
                    htmlFor={nameId}
                    label="Name"
                    description="Optional. You can name them later."
                    errors={errors.name}
                >
                    <Input
                        id={nameId}
                        name="name"
                        value={values.name}
                        autoComplete="off"
                        autoFocus
                        onChange={(event) => change("name", event.target.value)}
                    />
                </Field>
                <FormSection boxed>
                    <div className="@container/price @max-sm/dialog:[&>div>:last-child]:min-h-10">
                        <Field
                            htmlFor={paidId}
                            label="Price"
                            description={
                                amount === null
                                    ? undefined
                                    : `Leave blank to pay ${quote}¢ or enter 0 for a free hire.`
                            }
                            errors={priceErrors}
                        >
                            <div className="grid items-center gap-x-2 gap-y-1 @min-[15rem]/price:grid-cols-[minmax(0,1fr)_6rem]">
                                <Input
                                    id={paidId}
                                    name="paid"
                                    rightAddon="¢"
                                    value={values.paid}
                                    placeholder={String(quote)}
                                    inputMode="numeric"
                                    autoComplete="off"
                                    onChange={(event) =>
                                        change("paid", event.target.value)
                                    }
                                />
                                <Text
                                    as="span"
                                    variant="supporting"
                                    className="min-h-[1lh] text-right tabular-nums"
                                >
                                    {difference && `(${difference})`}
                                </Text>
                            </div>
                        </Field>
                    </div>
                    <LiveRegion>
                        <CheckboxCard
                            label="Use price paid for rating"
                            className="@max-sm/dialog:[&_.text-muted]:min-h-[2lh] @max-[15rem]/dialog:p-2! @max-[15rem]/dialog:[&_label]:gap-2!"
                            wrap
                            description={
                                rateAtPaid
                                    ? amount !== null
                                        ? amount === quote
                                            ? `Rating ${quote}¢. It changes with the price.`
                                            : `Rating ${amount}¢. Untick to keep ${quote}¢.`
                                        : `Untick to keep ${quote}¢.`
                                    : `Rating ${quote}¢, whatever you pay.`
                            }
                            checked={rateAtPaid}
                            disabled={frozen}
                            onCheckedChange={(checked) =>
                                change("rate", checked ? "paid" : "")
                            }
                        />
                    </LiveRegion>
                </FormSection>
            </Stack>
            {!conflicted && (uncertain || !!notice) && (
                <InlineGroup>
                    {[
                        ["Reload page", location.href],
                        ["Sign in again", props.signInHref],
                    ].map(([label, href]) => (
                        <Button
                            key={label}
                            size="sm"
                            disabled={pending}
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
