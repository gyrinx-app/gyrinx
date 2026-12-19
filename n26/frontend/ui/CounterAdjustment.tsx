import {
    createContext,
    useContext,
    useId,
    useState,
    type FormEvent,
} from "react";
import {
    showSuccessToast,
    useWorkflowForm,
    Dialog,
    FieldErrorSummary,
    FieldErrors,
    FormSection,
    Text,
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FormActions,
    Input,
    Stack,
    WorkflowPage,
} from ".";
import { fieldErrors } from "../http/command";

type CounterPage = {
    requestKey: string;
    recoveryKey: string;
    title: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    back: string;
    breadcrumbs: Array<{ label: string; href?: string }>;
};

export type CounterAdjustmentProps = {
    value: number;
    recorded: number;
    change: string;
    errors: string[];
    maximum: number;
    minimum?: number;
    isIncome?: boolean;
    inputValue?: string;
    page?: CounterPage;
};

const PageSubmit = createContext<null | "save" | "reset">(null);

type Reading = { value: number; recorded: number };
function reading(data: unknown): data is Reading & Record<string, unknown> {
    return (
        !!data &&
        typeof data === "object" &&
        "value" in data &&
        "recorded" in data &&
        Number.isInteger(data.value) &&
        Number.isInteger(data.recorded)
    );
}
export function CounterAdjustment(
    props: CounterAdjustmentProps & {
        dismiss?: () => void;
        onSaved?: (table: unknown) => void;
    },
) {
    if (!props.page)
        return props.isIncome ? (
            <IncomeAdjustment {...props} />
        ) : (
            <AmountAdjustment {...props} />
        );
    return <AdjustmentPage {...props} page={props.page} />;
}

function AdjustmentPage(
    props: CounterAdjustmentProps & {
        page: CounterPage;
        dismiss?: () => void;
        onSaved?: (table: unknown) => void;
    },
) {
    const { page, dismiss, onSaved } = props;
    const [snapshot, setSnapshot] = useState<Reading>();
    const [current, setCurrent] = useState<Reading>();
    const [saved, setSaved] = useState(false);
    const [reset, setReset] = useState(false);
    const field = props.isIncome ? "value" : "change";
    const workflow = useWorkflowForm({
        values: {
            request_key: page.requestKey,
            baseline: String(props.value) + ":" + props.recorded,
        },
        csrfToken: page.csrfToken,
        commandHref: page.action,
        recoveryKey: page.recoveryKey,
        errors: { [field]: props.errors },
        interpret(status, data) {
            if (
                status === 200 &&
                reading(data) &&
                typeof data.notice === "string" &&
                data.requestKey === workflow.values.request_key
            ) {
                setSnapshot({ value: data.value, recorded: data.recorded });
                workflow.setValues({
                    request_key: crypto.randomUUID(),
                    baseline: String(data.value) + ":" + data.recorded,
                });
                setSaved(true);
                showSuccessToast(data.notice);
                onSaved?.(data.table);
                return { kind: "updated" };
            }
            if (status === 409 && fieldErrors(data.errors)) {
                if (reading(data.current)) setCurrent(data.current);
                return { kind: "conflict", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const restored = workflow.recoveredSubmission?.body;
    const input = {
        ...props,
        ...snapshot,
        errors: workflow.errors[field] ?? [],
        inputValue:
            restored?.get("value") ??
            (snapshot ? String(snapshot.value) : props.inputValue),
        change: restored?.get("change") ?? (snapshot ? "" : props.change),
    };
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const button = (event.nativeEvent as SubmitEvent).submitter;
        const resetting = workflow.uncertain
            ? (restored?.has("reset") ?? reset)
            : button instanceof HTMLButtonElement && button.name === "reset";
        setReset(resetting);
        setSaved(false);
        const body = new URLSearchParams({
            adjust: "1",
            back: page.back,
            ...workflow.values,
        });
        if (dismiss) body.set("table", "1");
        if (resetting) body.set("reset", "1");
        body.set(
            field,
            String(new FormData(event.currentTarget).get(field) ?? ""),
        );
        void workflow.submit(body);
    }
    const pending = workflow.pending ? (reset ? "reset" : "save") : null;
    const messages = [
        workflow.notice,
        ...(workflow.errors.__all__ ?? []),
    ].filter(Boolean);
    const currentAdjustment = Math.max(
        props.minimum ?? 0,
        current?.recorded ?? 0,
    );
    const fields = (
        <PageSubmit value={pending}>
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={page.csrfToken}
            />
            <input type="hidden" name="back" value={page.back} />
            <input type="hidden" name="adjust" value="1" />
            {pending === "reset" && (
                <input type="hidden" name="reset" value="1" />
            )}
            <fieldset
                disabled={workflow.frozen}
                key={workflow.values.request_key}
                onChange={() => {
                    workflow.clearFieldError(field);
                    setSaved(false);
                }}
            >
                {props.isIncome ? (
                    <IncomeAdjustment {...input} />
                ) : (
                    <AmountAdjustment {...input} />
                )}
            </fieldset>
            {current && (
                <Text variant="supporting">
                    Current income {current.value}¢ · contributions{" "}
                    {current.value - currentAdjustment}¢ · manual adjustment{" "}
                    {currentAdjustment}¢
                </Text>
            )}
        </PageSubmit>
    );
    const actions = (
        <FormActions
            issueCount={input.errors.length}
            issueRef={messages.length ? undefined : workflow.summary}
        >
            {messages.length > 0 && (
                <FieldErrorSummary
                    ref={workflow.summary}
                    aria-label="Save errors"
                >
                    <FieldErrors errors={messages} />
                </FieldErrorSummary>
            )}
            {dismiss ? (
                <Button
                    variant="ghost"
                    disabled={workflow.pending}
                    onClick={dismiss}
                >
                    Cancel
                </Button>
            ) : (
                <ButtonLink href={page.cancelUrl} variant="ghost">
                    {saved ? "Done" : "Cancel"}
                </ButtonLink>
            )}
            {workflow.conflicted ? (
                <Button
                    onClick={() => workflow.review(dismiss ?? location.href)}
                >
                    Review current counter
                </Button>
            ) : (
                <Button
                    variant="success"
                    type="submit"
                    disabled={workflow.pending}
                    busy={pending === "save"}
                >
                    {workflow.uncertain ? "Retry save" : page.submitLabel}
                </Button>
            )}
        </FormActions>
    );
    if (dismiss)
        return (
            <Dialog
                title={page.title}
                pending={workflow.pending}
                onDismiss={dismiss}
                onSubmit={submit}
                formProps={{ noValidate: true }}
            >
                {fields}
                {actions}
            </Dialog>
        );
    return (
        <WorkflowPage
            title={page.title}
            method="post"
            action={page.action}
            noValidate
            onSubmit={submit}
            aria-busy={workflow.pending}
            breadcrumb={<Breadcrumbs items={page.breadcrumbs} />}
            footer={actions}
        >
            <FormSection boxed>{fields}</FormSection>
        </WorkflowPage>
    );
}

function IncomeAdjustment(props: CounterAdjustmentProps) {
    const id = useId();
    const pending = useContext(PageSubmit);
    const [value, setValue] = useState(props.inputValue ?? String(props.value));
    const minimum = props.minimum ?? 0;
    const contributions = props.value - Math.max(minimum, props.recorded);
    const amount = Number(value);
    const valid = value.trim() !== "" && Number.isInteger(amount);
    return (
        <Stack spacing="generous">
            <Field label="Income *" htmlFor={id} errors={props.errors}>
                <Input
                    id={id}
                    name="value"
                    type="number"
                    required
                    min={contributions + minimum}
                    max={contributions + 2147483647}
                    value={value}
                    onChange={(event) => setValue(event.target.value)}
                    className="h-16! text-left text-4xl! font-semibold tabular-nums"
                />
            </Field>
            <div className="space-y-2 text-sm text-muted">
                <p aria-live="polite" aria-atomic="true">
                    Contributions {contributions}¢ · manual adjustment{" "}
                    {valid ? `${amount - contributions}¢` : "—"}
                </p>
                <p>
                    The adjustment stays until you change or reset it. Add
                    collected income to your gang's credits.
                </p>
                {/* Save follows this field. Enter must never activate Reset. */}
                <Button
                    type="submit"
                    hidden
                    onClick={(event) => {
                        if (props.page) return;
                        // The gang sheet's Cotton form marks the submitter busy.
                        // Activate its unnamed Save button with its own guards.
                        event.preventDefault();
                        event.currentTarget.form
                            ?.querySelector<HTMLButtonElement>(
                                'button[type="submit"]:not([name], [hidden])',
                            )
                            ?.click();
                    }}
                />
                <Button
                    type="submit"
                    name="reset"
                    value="1"
                    formNoValidate
                    size="sm"
                    busy={pending === "reset"}
                    disabled={props.recorded === minimum || pending !== null}
                >
                    Reset adjustment
                </Button>
            </div>
        </Stack>
    );
}

function AmountAdjustment(props: CounterAdjustmentProps) {
    const id = useId();
    const [change, setChange] = useState(props.change);
    const amount = change.trim() === "" ? 0 : Number(change);
    const valid = Number.isInteger(amount) && Math.abs(amount) <= props.maximum;
    const delta = valid
        ? Math.max((props.minimum ?? 0) - props.recorded, amount)
        : 0;
    const contribution =
        props.value - Math.max(props.minimum ?? 0, props.recorded);
    const value = valid ? contribution + props.recorded + delta : props.value;
    return (
        <Stack spacing="generous">
            <div
                className="space-y-1 text-left"
                aria-live="polite"
                aria-atomic="true"
            >
                <p className="text-sm text-muted">Value</p>
                <p
                    className="text-4xl font-semibold tabular-nums"
                    data-counter-preview
                >
                    {value}
                </p>
                <p
                    className="text-sm tabular-nums text-muted"
                    data-counter-delta
                >
                    {delta >= 0 ? "+" : ""}
                    {delta}
                </p>
            </div>
            <Field
                label="Change *"
                htmlFor={id}
                errors={props.errors}
                description="Use a positive number to add or a negative number to remove."
            >
                <Input
                    id={id}
                    name="change"
                    type="number"
                    required
                    min={-props.maximum}
                    max={props.maximum}
                    value={change}
                    onChange={(event) => setChange(event.target.value)}
                />
            </Field>
        </Stack>
    );
}
