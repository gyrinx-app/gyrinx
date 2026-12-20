import { useState } from "react";
import { fieldErrors } from "../http/command";
import {
    Button,
    Dialog,
    InlineGroup,
    RadioCard,
    RadioCards,
    useWorkflowForm,
    type WorkflowResult,
} from "../ui";
import { CommandActions } from "../ui/CommandFormPage";

type Offer = {
    kind: "delete" | "refund";
    requestKey: string;
    name: string;
    purchase: string;
    models: string[];
    leaving: string[];
    staying: string[];
    gear: string[];
    retained: string[];
    fixed: string[];
    full: string;
    partial: string;
};

export type DepartureData = {
    offer: Offer | null;
    commandHref: string;
    sheetHref: string;
    signInHref: string;
    csrfToken: string;
    recoveryKey: string;
    reason: string;
};

function isOffer(value: unknown): value is Offer {
    if (!value || typeof value !== "object") return false;
    const row = value as Record<string, unknown>;
    return (
        (row.kind === "delete" || row.kind === "refund") &&
        typeof row.requestKey === "string" &&
        !!row.requestKey.trim() &&
        ["name", "purchase", "full", "partial"].every(
            (k) => typeof row[k] === "string",
        ) &&
        ["models", "leaving", "staying", "gear", "retained", "fixed"].every(
            (k) => {
                const names = row[k];
                return (
                    Array.isArray(names) &&
                    names.every((name) => typeof name === "string")
                );
            },
        )
    );
}

function retainedOffer(labels: URLSearchParams, key: string) {
    try {
        const offer: unknown = JSON.parse(labels.get("offer") ?? "");
        if (isOffer(offer) && offer.requestKey === key) return offer;
    } catch {
        // Older drafts may lack display labels. Never describe a newer offer as the original.
    }
    return null;
}

const names = new Intl.ListFormat("en-GB");
function lead(offer: Offer) {
    const lines = [];
    if (offer.purchase) lines.push(`This also removes ${offer.purchase}.`);
    if (offer.leaving.length > 1)
        lines.push(`${names.format(offer.leaving)} leave the roster.`);
    if (offer.fixed.length)
        lines.push(`You lose ${names.format(offer.fixed)} with this model.`);
    if (offer.kind === "delete" || !offer.full)
        lines.push("You get no refund.");
    else if (!offer.gear.length) lines.push(`You get ${offer.full} back.`);
    return lines.join(" ");
}

export function DepartureDialog({
    data,
    onDismiss,
    returnFocusId,
    onNavigate,
}: {
    data: DepartureData;
    onDismiss: () => void;
    returnFocusId?: string;
    onNavigate?: (href: string) => void;
}) {
    const [current, setCurrent] = useState(data.offer);
    const form = useWorkflowForm({
        values: { kit: "" },
        errors: {},
        commandHref: data.commandHref,
        csrfToken: data.csrfToken,
        recoveryKey: data.recoveryKey,
        onNavigate: onNavigate ?? ((href) => location.replace(href)),
        interpret(status, response): WorkflowResult | null {
            if (!key || response.requestKey !== key) return null;
            if (
                status === 200 &&
                response.outcome === "saved" &&
                response.nextUrl === data.sheetHref
            )
                return { kind: "saved", nextUrl: data.sheetHref };
            if (
                (status === 409 || status === 422) &&
                response.outcome === "refused" &&
                fieldErrors(response.errors) &&
                Object.values(response.errors).some((lines) =>
                    lines.some((line) => line.trim()),
                ) &&
                (response.offer === null ||
                    (isOffer(response.offer) &&
                        response.offer.requestKey !== key))
            ) {
                setCurrent(response.offer);
                form.setValues({ kit: "" });
                return {
                    kind: "invalid",
                    errors: response.errors,
                    terminal: true,
                };
            }
            return null;
        },
    });
    const saved = form.recoveredSubmission;
    const key = saved
        ? (saved.body.get("request_key") ?? "")
        : current?.requestKey;
    const offer = saved ? retainedOffer(saved.labels, key ?? "") : current;
    const refund = offer?.kind === "refund";
    const action = refund ? "Refund" : "Delete";
    const choosing = !!offer?.gear.length;
    const submit = form.uncertain ? "Retry save" : offer ? action : "";
    function choose(kit: string) {
        form.clearFeedback();
        form.setValues({ kit });
    }
    return (
        <Dialog
            title={offer ? `${action} ${offer.name}?` : "Model removal"}
            lead={
                offer
                    ? lead(offer)
                    : form.uncertain
                      ? "Check the earlier request before making another change."
                      : data.reason
            }
            onDismiss={onDismiss}
            formProps={{
                method: "post",
                action: data.commandHref,
                onKeyDown: (event) => {
                    if (
                        event.key === "Enter" &&
                        event.target instanceof HTMLInputElement
                    )
                        event.preventDefault();
                },
            }}
            pending={form.frozen}
            returnFocusId={returnFocusId}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.pending || (!offer && !form.uncertain)) return;
                const body = new URLSearchParams({
                    request_key: key ?? "",
                    kit: choosing ? form.values.kit : "with",
                });
                void form.submit(
                    body,
                    new URLSearchParams({ offer: JSON.stringify(offer) }),
                );
            }}
            footer={
                <CommandActions
                    workflow={form}
                    cancelUrl=""
                    onDismiss={form.uncertain ? undefined : onDismiss}
                    cancelLabel={offer ? "Cancel" : "Close"}
                    inlineFields={choosing ? ["kit"] : []}
                    submitLabel={submit}
                    variant={refund ? "success" : "danger"}
                />
            }
        >
            {offer && choosing && (
                <RadioCards
                    legend="What happens to the equipment?"
                    min="100%"
                    description={names.format([
                        ...offer.gear,
                        ...offer.retained,
                    ])}
                    errors={form.errors.kit}
                >
                    <RadioCard
                        name="kit"
                        value="stash"
                        label="Move it to the stash"
                        description={[
                            offer.partial
                                ? `Get ${offer.partial} back.`
                                : refund
                                  ? "No refund."
                                  : "",
                            offer.staying.length
                                ? `Keep ${names.format(offer.staying)} in the stash.`
                                : "",
                        ]
                            .filter(Boolean)
                            .join(" ")}
                        checked={form.values.kit === "stash"}
                        disabled={form.frozen}
                        onChange={() => choose("stash")}
                    />
                    <RadioCard
                        name="kit"
                        value="with"
                        label={
                            refund
                                ? "Refund it with the model"
                                : "Delete it with the model"
                        }
                        description={[
                            offer.full ? `Get ${offer.full} back.` : "",
                            offer.staying.length
                                ? `Remove ${names.format(offer.models)} from the roster.`
                                : "",
                        ]
                            .filter(Boolean)
                            .join(" ")}
                        checked={form.values.kit === "with"}
                        disabled={form.frozen}
                        onChange={() => choose("with")}
                    />
                </RadioCards>
            )}
            {(form.uncertain || !!form.notice) && (
                <InlineGroup>
                    {[
                        ["Reload page", location.href],
                        ["Sign in again", data.signInHref],
                    ].map(([label, href]) => (
                        <Button
                            type="button"
                            size="sm"
                            key={label}
                            disabled={form.pending}
                            onClick={(event) => {
                                if (!form.uncertain) {
                                    location.replace(href);
                                } else if (event.currentTarget.form)
                                    form.recoverAt(
                                        href,
                                        event.currentTarget.form,
                                    );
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
