import { CommandError, postForm } from "../http/command";
import { useEffect, useRef, useState } from "react";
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
        description: "The default for fighters.",
    },
    {
        value: "lost",
        label: "Is lost",
        description: "The default for vehicles, Brutes and Hangers-on.",
    },
    { value: "", label: "Stays with the model" },
];

function OptionCards({
    name,
    options,
    selected,
    onSelect,
}: {
    name: string;
    options: Option[];
    selected: string;
    onSelect: (value: string) => void;
}) {
    return options.map((option) => (
        <RadioCard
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
    const [status, setStatus] = useState(
        data.kind === "status" ? data.current : "",
    );
    const [kit, setKit] = useState(
        data.kind === "status" ? (data.kitDefault ?? "") : "",
    );
    const [credits, setCredits] = useState("");
    const [payee, setPayee] = useState("");
    const [pending, setPending] = useState("");
    const [unconfirmed, setUnconfirmed] = useState(false);
    const [error, setError] = useState("");
    const submitting = useRef(false);

    useEffect(() => {
        function resetPending(event: PageTransitionEvent) {
            if (event.persisted) {
                submitting.current = false;
                setPending("");
            }
        }
        window.addEventListener("pageshow", resetPending);
        return () => window.removeEventListener("pageshow", resetPending);
    }, []);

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
            pending={!!pending}
            onDismiss={onDismiss}
            returnFocusId={returnFocusId}
            onSubmit={async (event) => {
                event.preventDefault();
                const button = (event.nativeEvent as SubmitEvent).submitter;
                const action =
                    data.kind === "status"
                        ? "save"
                        : (button as HTMLButtonElement | null)?.value;
                if (submitting.current || unconfirmed || !action) {
                    event.preventDefault();
                    return;
                }
                submitting.current = true;
                setPending(action);
                setError("");
                try {
                    const fields = new FormData(event.currentTarget);
                    if (data.kind === "ransom") fields.set("outcome", action);
                    const result = await postForm(
                        data.action,
                        fields,
                        csrfToken,
                    );
                    if (
                        result.status === 200 &&
                        typeof result.data.destination === "string"
                    ) {
                        location.assign(result.data.destination);
                        return;
                    }
                    setError(
                        typeof result.data.error === "string"
                            ? result.data.error
                            : "Could not save the change.",
                    );
                } catch (error) {
                    if (
                        error instanceof CommandError &&
                        error.outcome === "unknown"
                    ) {
                        setUnconfirmed(true);
                        setError(
                            "The save may have completed. Reload to check the current status.",
                        );
                    } else
                        setError(
                            error instanceof Error
                                ? error.message
                                : "Could not save the change.",
                        );
                }
                submitting.current = false;
                setPending("");
            }}
        >
            {error && <InlineError>{error}</InlineError>}
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {unconfirmed ? (
                <Button onClick={() => location.reload()}>Reload</Button>
            ) : data.kind === "status" ? (
                <>
                    <RadioCards legend="Status">
                        <OptionCards
                            name="status"
                            options={data.statuses}
                            selected={status}
                            onSelect={setStatus}
                        />
                    </RadioCards>
                    {data.kitDefault !== null && (
                        <RadioCards
                            legend="If they died, their kit"
                            description="Applies to paid kit when you select Dead. Built-in kit stays with the model."
                        >
                            <OptionCards
                                name="kit"
                                options={kitOptions}
                                selected={kit}
                                onSelect={setKit}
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
                            selected={credits}
                            onSelect={setCredits}
                        />
                    </RadioCards>
                    <RadioCards legend="Paid to">
                        <OptionCards
                            name="to"
                            options={data.payees}
                            selected={payee}
                            onSelect={setPayee}
                        />
                        <RadioCard
                            name="to"
                            value=""
                            label="A gang not on Gyrinx"
                            description="The credits leave your gang. No gang on Gyrinx receives them."
                            checked={!payee}
                            onChange={() => setPayee("")}
                            className="col-span-full"
                        />
                    </RadioCards>
                </>
            )}
            <FormActions>
                <Button
                    variant="ghost"
                    onClick={onDismiss}
                    disabled={!!pending}
                >
                    Cancel
                </Button>
                {unconfirmed ? null : data.kind === "status" ? (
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
                            Could not pay — model dies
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
