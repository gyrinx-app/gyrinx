import { useWorkflowForm } from "./useWorkflowForm";
import { useLayoutEffect, useRef, useState } from "react";
import {
    Button,
    ButtonLink,
    Dialog,
    FormActions,
    InlineError,
    RadioCard,
    RadioCards,
} from "./index";

type Option = { value: string; label: string; description?: string };
export type StatusDialogData = {
    action: string;
    revision?: string;
    title: string;
    recoveryOnly?: boolean;
    lead: string;
} & (
    | {
          kind: "status";
          statuses: Option[];
          current: string;
          kitDefault: string | null;
      }
    | { kind: "ransom"; amounts: number[]; payees: Option[] }
);

const kitOptions: Option[] = [
    {
        value: "stash",
        label: "Goes to the stash",
        description: "The rules' default for a fighter.",
    },
    {
        value: "lost",
        label: "Is lost",
        description:
            "The rules' default for a Vehicle, a Brute or a Hanger-on.",
    },
    { value: "", label: "Stays with the model", description: "Nothing moves." },
];

function OptionCards({
    name,
    options,
    selected,
    onSelect,
    disabled,
}: {
    name: string;
    options: Option[];
    selected: string;
    onSelect: (value: string) => void;
    disabled: boolean;
}) {
    return options.map((option) => (
        <RadioCard
            disabled={disabled}
            key={option.value}
            name={name}
            value={option.value}
            label={option.label}
            description={option.description}
            checked={selected === option.value}
            onChange={() => onSelect(option.value)}
        />
    ));
}

export function statusRecoveryKey(data: StatusDialogData) {
    return `n26:status-command:${data.action.split("?")[0]}`;
}

export function StatusDialog({
    data,
    csrfToken,
    onDismiss,
    returnFocusId,
    sheet,
}: {
    data: StatusDialogData;
    csrfToken: string;
    onDismiss: () => void;
    returnFocusId?: string;
    sheet?: {
        id: string;
        recoveryKey: string;
        onSaved: (message: string) => void;
        onFrozen?: (frozen: boolean) => void;
        review: () => void;
        reviewLabel?: string;
        refreshSession?: () => Promise<string>;
        signInHref?: string;
    };
}) {
    const message = useRef("");
    const key = useRef("");
    const [action, setAction] = useState("");
    const form = useWorkflowForm({
        values: {
            request_key: "",
            status: data.kind === "status" ? data.current : "",
            kit: data.kind === "status" ? (data.kitDefault ?? "") : "",
            credits: "",
            to: "",
        },
        optionalRecoveryFields: ["status", "kit", "credits", "to"],
        errors: {},
        commandHref: data.action,
        refreshSession: sheet?.refreshSession,
        csrfToken,
        recoveryKey: sheet?.recoveryKey ?? statusRecoveryKey(data),
        uncertainNotice:
            sheet && data.kind === "ransom"
                ? "Retry to confirm the ransom. Your gang won’t pay twice."
                : undefined,
        onComplete: () => sheet?.onSaved(message.current),
        interpret(code, response) {
            if (sheet) {
                if (
                    code === 200 &&
                    typeof response.message === "string" &&
                    response.requestKey === key.current
                ) {
                    message.current = response.message;
                    return { kind: "completed" };
                }
                if (
                    code === 409 &&
                    response.code === "sheet_changed" &&
                    typeof response.error === "string"
                ) {
                    return {
                        kind: "conflict",
                        errors: { form: [response.error] },
                    };
                }
                if (
                    code === 422 &&
                    typeof response.error === "string" &&
                    (response.field === "status" ||
                        response.field === "credits" ||
                        response.field === "to" ||
                        response.field === "kit")
                )
                    return {
                        kind: "invalid",
                        errors: { [response.field]: [response.error] },
                    };
                if (code !== 422) return null;
            }
            if (code === 200 && typeof response.destination === "string")
                return { kind: "saved", nextUrl: response.destination };
            if (code === 422 && typeof response.error === "string")
                return { kind: "invalid", errors: { form: [response.error] } };
            return null;
        },
    });
    function select(field: "status" | "kit" | "credits" | "to", value: string) {
        form.clearFieldError(field);
        form.setValues((fields) => ({ ...fields, [field]: value }));
    }
    const formRef = useRef<HTMLFormElement>(null);
    const wasDead = useRef(form.values.status === "dead");
    useLayoutEffect(() => {
        // The fixed footer can leave a newly revealed kit decision below the fold.
        const dead = form.values.status === "dead";
        const focus =
            formRef.current?.querySelector('[aria-invalid="true"]') ??
            (dead && !wasDead.current
                ? formRef.current
                      ?.querySelector('input[name="kit"]')
                      ?.closest("fieldset")
                : null);
        focus?.scrollIntoView?.({ block: "nearest" });
        if (focus && !form.frozen && Object.keys(form.errors).length) {
            const control =
                focus.querySelector<HTMLInputElement>("input:checked") ??
                focus.querySelector<HTMLInputElement>("input");
            control?.focus();
        }
        wasDead.current = dead;
    }, [form.values.status, form.errors, form.frozen]);
    useLayoutEffect(() => {
        if (!form.pending && form.uncertain)
            formRef.current
                ?.querySelector<HTMLButtonElement>('button[type="submit"]')
                ?.focus();
    }, [form.pending, form.uncertain, form.conflicted]);
    const onFrozen = sheet?.onFrozen;
    useLayoutEffect(() => {
        onFrozen?.(form.frozen);
    }, [onFrozen, form.frozen]);
    const pending = form.pending ? action : "";
    const error = form.notice || form.errors.form?.[0];
    const issues = ["status", "kit", "credits", "to"].filter(
        (field) => form.errors[field]?.length,
    ).length;

    if (data.recoveryOnly && !form.uncertain) return null;
    return (
        <Dialog
            title={data.title}
            lead={data.lead}
            formProps={{
                ref: formRef,
                method: "post",
                action: data.action,
                onKeyDown: (event) => {
                    if (
                        data.kind === "ransom" &&
                        event.key === "Enter" &&
                        event.target instanceof HTMLInputElement
                    ) {
                        event.preventDefault();
                    }
                },
            }}
            pending={form.frozen}
            onDismiss={onDismiss}
            returnFocusId={returnFocusId}
            footer={
                <>
                    {error && (
                        <InlineError>
                            {form.needsSession
                                ? "Sign in with the same account, then try saving again."
                                : error}
                        </InlineError>
                    )}
                    <FormActions issueCount={issues}>
                        {form.needsSession && sheet?.signInHref && (
                            <ButtonLink
                                variant="ghost"
                                href={sheet.signInHref}
                                target="_blank"
                                rel="noopener"
                            >
                                Sign in again
                            </ButtonLink>
                        )}
                        <Button
                            variant="ghost"
                            onClick={onDismiss}
                            disabled={form.frozen}
                        >
                            Cancel
                        </Button>
                        {form.conflicted && sheet ? (
                            <Button type="submit">
                                {sheet.reviewLabel ?? "Review roster"}
                            </Button>
                        ) : form.uncertain ? (
                            <Button type="submit" busy={form.pending}>
                                Retry save
                            </Button>
                        ) : data.kind === "status" ? (
                            <Button
                                type="submit"
                                variant="success"
                                busy={pending === "save"}
                            >
                                Save
                            </Button>
                        ) : (
                            <>
                                <Button
                                    type="submit"
                                    name="outcome"
                                    value="unpaid"
                                    variant="danger"
                                    busy={pending === "unpaid"}
                                >
                                    Could not pay — they die
                                </Button>
                                <Button
                                    type="submit"
                                    name="outcome"
                                    value="paid"
                                    variant="success"
                                    busy={pending === "paid"}
                                >
                                    Pay
                                </Button>
                            </>
                        )}
                    </FormActions>
                </>
            }
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending) return;
                if (form.conflicted && sheet) {
                    form.review(sheet.review);
                    return;
                }
                if (form.uncertain) {
                    key.current = form.values.request_key || key.current;
                    void form.submit(new URLSearchParams());
                    return;
                }
                const button = (event.nativeEvent as SubmitEvent)
                    .submitter as HTMLButtonElement | null;
                if (data.kind === "ransom" && !button?.value) return;
                const body = new URLSearchParams();
                new FormData(event.currentTarget).forEach((value, key) =>
                    body.set(key, String(value)),
                );
                if (data.kind === "ransom") body.set("outcome", button!.value);
                key.current = crypto.randomUUID();
                body.set("request_key", key.current);
                let labels;
                if (sheet) {
                    body.set("sheet", sheet.id);
                    body.set("revision", data.revision ?? "");
                    labels = new URLSearchParams({
                        status: JSON.stringify(data),
                    });
                }
                setAction(button?.value || "save");
                void form.submit(body, labels);
            }}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {data.kind === "status" ? (
                <>
                    <RadioCards legend="Status" errors={form.errors.status}>
                        <OptionCards
                            name="status"
                            options={data.statuses}
                            disabled={form.frozen}
                            selected={form.values.status}
                            onSelect={(value) => select("status", value)}
                        />
                    </RadioCards>
                    {data.kitDefault !== null &&
                        form.values.status === "dead" && (
                            <RadioCards
                                legend="What happens to their kit?"
                                errors={form.errors.kit}
                                description="This applies to the kit you paid for. Built-in kit stays with the model."
                            >
                                <OptionCards
                                    name="kit"
                                    options={kitOptions}
                                    disabled={form.frozen}
                                    selected={form.values.kit}
                                    onSelect={(value) => select("kit", value)}
                                />
                            </RadioCards>
                        )}
                </>
            ) : (
                <>
                    <RadioCards
                        legend="The ransom"
                        min="6rem"
                        errors={form.errors.credits}
                    >
                        <OptionCards
                            name="credits"
                            options={data.amounts.map((amount) => ({
                                value: String(amount),
                                label: amount + "¢",
                            }))}
                            disabled={form.frozen}
                            selected={form.values.credits}
                            onSelect={(value) => select("credits", value)}
                        />
                    </RadioCards>
                    <RadioCards legend="Paid to" errors={form.errors.to}>
                        <OptionCards
                            name="to"
                            options={data.payees}
                            disabled={form.frozen}
                            selected={form.values.to}
                            onSelect={(value) => select("to", value)}
                        />
                        <RadioCard
                            name="to"
                            value=""
                            label="A gang not on Gyrinx"
                            description="The credits leave your gang without going to another gang here."
                            disabled={form.frozen}
                            checked={!form.values.to}
                            onChange={() => select("to", "")}
                            className="col-span-full"
                        />
                    </RadioCards>
                </>
            )}
        </Dialog>
    );
}
