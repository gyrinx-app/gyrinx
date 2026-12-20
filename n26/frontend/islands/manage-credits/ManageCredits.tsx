import { type ComponentProps, useState } from "react";
import { fieldErrors } from "../../http/command";
import { CommandActions } from "../../ui/CommandFormPage";
import {
    Breadcrumbs,
    ButtonLink,
    Field,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
    UserLink,
    WorkflowPage,
    useWorkflowForm,
} from "../../ui";

const MAX_CHANGE = 1_000_000;

type Errors = Record<string, string[]>;
export interface ManageCreditsProps {
    gangName: string;
    balance: number;
    gangHref: string;
    owner: ComponentProps<typeof UserLink>;
    historyHref: string;
    directions: Array<{ value: string; label: string; description: string }>;
    values: {
        direction: string;
        amount: string | number;
        note: string;
        request_key: string;
    };
    errors: Errors;
    noteHelp: string;
    back: string;
    action: string;
    commandHref: string;
    csrfToken: string;
    recoveryKey: string;
}

export function ManageCredits(
    props: ManageCreditsProps & {
        onNavigate?: (url: string) => void;
        onReload?: () => void;
    },
) {
    const [balance, setBalance] = useState(props.balance);
    const form = useWorkflowForm({
        ...props,
        uncertainNotice:
            "Retry to confirm the save. This will not change the balance twice.",
        interpret(status, data) {
            if (status === 200 && typeof data.nextUrl === "string")
                return { kind: "saved", nextUrl: data.nextUrl };
            if (
                (status === 422 || status === 409) &&
                fieldErrors(data.errors) &&
                typeof data.balance === "number"
            ) {
                setBalance(data.balance);
                return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
    });
    const { values, setValues, errors, pending, uncertain, save } = form;
    const amount = Number(values.amount);
    const validAmount =
        /^\d+(?:\.0+)?$/.test(String(values.amount)) &&
        amount >= 1 &&
        amount <= MAX_CHANGE;
    const removing = values.direction === "remove";
    const overdrawn = removing && validAmount && amount > balance;

    function balanceHint() {
        // A conflict or lost response may mean the balance already includes this change.
        if (
            uncertain ||
            !validAmount ||
            (!removing && values.direction !== "add")
        )
            return;
        if (
            Object.entries(errors).some(
                ([field, messages]) => field !== "note" && messages.length,
            )
        )
            return;
        if (overdrawn) return `Only ${balance}¢ available`;
        return `${removing ? balance - amount : balance + amount}¢ after saving`;
    }

    return (
        <WorkflowPage
            title="Manage credits"
            lead={`${props.gangName} has ${balance}¢.`}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: <UserLink {...props.owner} /> },
                        { label: props.gangName, href: props.gangHref },
                        { label: "Manage credits" },
                    ]}
                />
            }
            actions={
                props.historyHref ? (
                    <ButtonLink href={props.historyHref} size="sm">
                        Credit history
                    </ButtonLink>
                ) : undefined
            }
            method="post"
            action={props.action}
            onSubmit={save}
            aria-busy={pending}
            footer={
                <CommandActions
                    workflow={form}
                    cancelUrl={props.back}
                    inlineFields={["direction", "amount", "note"]}
                    submitLabel={uncertain ? "Retry save" : "Save"}
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <input type="hidden" name="back" value={props.back} />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <fieldset disabled={form.frozen} className="contents">
                <FormSection boxed>
                    <RadioCards
                        legend="Add or remove *"
                        min="12rem"
                        errors={errors.direction}
                    >
                        {props.directions.map((choice) => (
                            <RadioCard
                                key={choice.value}
                                name="direction"
                                {...choice}
                                checked={values.direction === choice.value}
                                onChange={() => {
                                    form.clearFieldError("direction");
                                    if (overdrawn)
                                        form.clearFieldError("amount");
                                    setValues({
                                        ...values,
                                        direction: choice.value,
                                    });
                                }}
                            />
                        ))}
                    </RadioCards>
                    <Field
                        label="Credits *"
                        htmlFor="credits-amount"
                        description={balanceHint()}
                        errors={errors.amount}
                    >
                        <Input
                            name="amount"
                            type="number"
                            min="1"
                            max={MAX_CHANGE}
                            inputMode="numeric"
                            required
                            value={values.amount}
                            onChange={(e) => {
                                form.clearFieldError("amount");
                                setValues({
                                    ...values,
                                    amount: e.target.value,
                                });
                            }}
                            rightAddon={
                                <span
                                    className="text-sm text-muted"
                                    aria-hidden="true"
                                >
                                    ¢
                                </span>
                            }
                        />
                    </Field>
                    <Field
                        label="Note"
                        htmlFor="credits-note"
                        description={props.noteHelp}
                        descriptionPlacement="before"
                        errors={errors.note}
                    >
                        <Input
                            name="note"
                            maxLength={255}
                            autoComplete="off"
                            value={values.note}
                            onChange={(e) => {
                                form.clearFieldError("note");
                                setValues({ ...values, note: e.target.value });
                            }}
                        />
                    </Field>
                </FormSection>
            </fieldset>
        </WorkflowPage>
    );
}
