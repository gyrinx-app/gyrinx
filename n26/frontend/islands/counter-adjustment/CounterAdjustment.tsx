import {
    createContext,
    useContext,
    useEffect,
    useId,
    useRef,
    useState,
    type FormEvent,
    type ReactNode,
} from "react";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FormActions,
    Input,
    Stack,
    WorkflowPage,
} from "../../ui";

type CounterPage = {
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

export function CounterAdjustment(props: CounterAdjustmentProps) {
    const fields = props.isIncome ? (
        <IncomeAdjustment {...props} />
    ) : (
        <AmountAdjustment {...props} />
    );
    if (!props.page) return fields;
    return <AdjustmentPage page={props.page}>{fields}</AdjustmentPage>;
}

function AdjustmentPage({
    page,
    children,
}: {
    page: CounterPage;
    children: ReactNode;
}) {
    const [pending, setPending] = useState<null | "save" | "reset">(null);
    const submitting = useRef(false);

    useEffect(() => {
        function restored(event: PageTransitionEvent) {
            if (!event.persisted) return;
            submitting.current = false;
            setPending(null);
        }
        window.addEventListener("pageshow", restored);
        return () => window.removeEventListener("pageshow", restored);
    }, []);

    function onSubmit(event: FormEvent) {
        if (submitting.current) {
            event.preventDefault();
            return;
        }
        const submitter = (event.nativeEvent as SubmitEvent).submitter;
        submitting.current = true;
        setPending(
            submitter instanceof HTMLButtonElement && submitter.name === "reset"
                ? "reset"
                : "save",
        );
    }

    return (
        <PageSubmit value={pending}>
            <WorkflowPage
                method="post"
                action={page.action}
                aria-busy={pending !== null}
                onSubmit={onSubmit}
                title={page.title}
                breadcrumb={
                    <Breadcrumbs
                        items={page.breadcrumbs.map((crumb) => ({
                            label: crumb.label,
                            href: crumb.href,
                        }))}
                    />
                }
                footer={
                    <FormActions>
                        <ButtonLink href={page.cancelUrl} variant="ghost">
                            Cancel
                        </ButtonLink>
                        <Button
                            type="submit"
                            variant="success"
                            busy={pending === "save"}
                            disabled={pending !== null}
                        >
                            {page.submitLabel}
                        </Button>
                    </FormActions>
                }
            >
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={page.csrfToken}
                />
                <input type="hidden" name="adjust" value="1" />
                <input type="hidden" name="back" value={page.back} />
                {pending === "reset" && (
                    <input type="hidden" name="reset" value="1" />
                )}
                {children}
            </WorkflowPage>
        </PageSubmit>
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
