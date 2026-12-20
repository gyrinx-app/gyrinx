import {
    createContext,
    useContext,
    useId,
    useEffect,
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
import { CounterChangeField, useCounterChange } from "./CounterChange";
import { SaveOnEnter } from "./Button";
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
        sheet?: { onFrozen: (value: boolean) => void; review: () => void };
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
        sheet?: { onFrozen: (value: boolean) => void; review: () => void };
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
                counter.setChange("");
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
    const onFrozen = props.sheet?.onFrozen;
    useEffect(() => {
        onFrozen?.(workflow.frozen);
    }, [onFrozen, workflow.frozen]);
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
    // After a lost reply the fresh reading may already include the submitted change.
    const [value, recorded] = workflow.values.baseline.split(":").map(Number);
    const counter = useCounterChange(
        restored && Number.isInteger(value) && Number.isInteger(recorded)
            ? { ...input, value, recorded }
            : input,
        input.change,
    );
    const blocked = !props.isIncome && !workflow.uncertain && counter.blocked;
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (blocked) return;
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
        if (dismiss && !props.sheet) body.set("table", "1");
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
                    <IncomeAdjustment
                        {...input}
                        uncertain={workflow.uncertain}
                    />
                ) : (
                    <CounterChangeField counter={counter} />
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
                    disabled={
                        workflow.pending ||
                        !!(props.sheet && workflow.uncertain)
                    }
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
                    onClick={() =>
                        workflow.review(
                            props.sheet?.review ?? dismiss ?? location.href,
                        )
                    }
                >
                    Review current counter
                </Button>
            ) : (
                <Button
                    variant="success"
                    type="submit"
                    disabled={workflow.pending || blocked}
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
                pending={
                    workflow.pending || !!(props.sheet && workflow.uncertain)
                }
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

function IncomeAdjustment(
    props: CounterAdjustmentProps & { uncertain?: boolean },
) {
    const id = useId();
    const pending = useContext(PageSubmit);
    const [value, setValue] = useState(props.inputValue ?? String(props.value));
    const [cleared, setCleared] = useState<string[]>();
    const errors = props.errors === cleared ? undefined : props.errors;
    const minimum = props.minimum ?? 0;
    const contributions = props.value - Math.max(minimum, props.recorded);
    // The stored adjustment has a 32-bit limit. Contributions sit outside it.
    const minimumTotal = Math.max(0, contributions + minimum);
    const maximumTotal = contributions + 2_147_483_647;
    const amount = Number(value);
    // IncomeValueForm accepts trailing decimal zeroes but rejects exponents.
    const valid =
        !props.uncertain &&
        !errors?.length &&
        /^-?[0-9]+(?:\.0+)?$/.test(value) &&
        amount >= minimumTotal &&
        amount <= maximumTotal;
    return (
        <Stack spacing="generous">
            <Field label="Income *" htmlFor={id} errors={errors}>
                <Input
                    id={id}
                    name="value"
                    type="number"
                    required
                    min={minimumTotal}
                    max={maximumTotal}
                    value={value}
                    onChange={(event) => {
                        setCleared(props.errors);
                        setValue(event.target.value);
                    }}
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
                <SaveOnEnter />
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
    const counter = useCounterChange(props, props.change);
    return <CounterChangeField counter={counter} />;
}
