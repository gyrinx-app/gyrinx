import { useWorkflowForm } from "./useWorkflowForm";
import { useState } from "react";
import {
    Button,
    Dialog,
    FormActions,
    InlineError,
    RadioCard,
    RadioCards,
} from "./index";

type Option = { value: string; label: string; description?: string };
export type StatusDialogData = {
    action: string;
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

export function StatusDialog({
    data,
    csrfToken,
    onDismiss,
    returnFocusId,
}: {
    data: StatusDialogData;
    csrfToken: string;
    onDismiss: () => void;
    returnFocusId?: string;
}) {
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
        csrfToken,
        recoveryKey: `n26:status-command:${data.action.split("?")[0]}`,
        interpret(code, response) {
            if (code === 200 && typeof response.destination === "string")
                return { kind: "saved", nextUrl: response.destination };
            if (code === 422 && typeof response.error === "string")
                return { kind: "invalid", errors: { form: [response.error] } };
            return null;
        },
    });
    function select(field: "status" | "kit" | "credits" | "to", value: string) {
        form.setValues((fields) => ({ ...fields, [field]: value }));
    }
    const pending = form.pending ? action : "";
    const error = form.notice || form.errors.form?.[0];

    if (data.recoveryOnly && !form.uncertain) return null;
    return (
        <Dialog
            title={data.title}
            lead={data.lead}
            formProps={{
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
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending) return;
                if (form.uncertain) {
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
                body.set("request_key", crypto.randomUUID());
                setAction(button?.value || "save");
                void form.submit(body);
            }}
        >
            {error && <InlineError>{error}</InlineError>}
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {data.kind === "status" ? (
                <>
                    <RadioCards legend="Status">
                        <OptionCards
                            name="status"
                            options={data.statuses}
                            disabled={form.frozen}
                            selected={form.values.status}
                            onSelect={(value) => select("status", value)}
                        />
                    </RadioCards>
                    {data.kitDefault !== null && (
                        <RadioCards
                            legend="If they died, their kit"
                            description="Applies only when the status is Dead. Covers the kit you paid for; built-in kit stays with the model."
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
                    <RadioCards legend="The ransom" min="6rem">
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
                    <RadioCards legend="Paid to">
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
                            description="The credits leave; nobody here receives them."
                            disabled={form.frozen}
                            checked={!form.values.to}
                            onChange={() => select("to", "")}
                            className="col-span-full"
                        />
                    </RadioCards>
                </>
            )}
            <FormActions>
                <Button
                    variant="ghost"
                    onClick={onDismiss}
                    disabled={form.frozen}
                >
                    Cancel
                </Button>
                {form.uncertain ? (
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
        </Dialog>
    );
}
