import { useState, type FormEvent } from "react";
import { DiceFields } from "../../action-workflow/DiceEntry";
import { decisionResult } from "../../alliances/responses";
import { fieldErrors, postForm } from "../../http/command";
import {
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    FormActions,
    FormSection,
    InlineGroup,
    RadioCard,
    RadioCards,
    RollResult,
    SectionHeading,
    Stack,
    Text,
    WorkflowPage,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";

type Decision = "" | "accept" | "decline";
type Receipt = {
    key: string;
    face: number;
    decision: Decision;
    ended: boolean;
    result: string;
};
export type InjuryProps = {
    name: string;
    ally: string;
    strong: boolean;
    available: boolean;
    last: boolean;
    revision: string;
    face: number | null;
    canRecord: boolean;
    receipt: Receipt | null;
    correction: string;
    href: string;
    gangHref: string;
    gangName: string;
    allianceHref: string;
    requestKey: string;
    csrfToken: string;
    recoveryKey: string;
    onNavigate?: (href: string) => void;
};

type Roll = { face: number; generated: boolean; decision: Decision };
function isFace(value: unknown): value is number {
    return (
        typeof value === "number" &&
        Number.isInteger(value) &&
        value >= 1 &&
        value <= 6
    );
}
function restore(key: string, props: InjuryProps): Roll {
    try {
        const saved = JSON.parse(sessionStorage.getItem(key) ?? "null");
        if (
            isFace(saved?.face) &&
            typeof saved.generated === "boolean" &&
            ["", "accept", "decline"].includes(saved.decision)
        )
            return saved;
    } catch {
        // A private browser may not retain an unsaved roll.
    }
    return {
        face: props.correction ? (props.face ?? 0) : 0,
        generated: false,
        decision: "",
    };
}
function outcome(face: number) {
    if (face <= 2) return "Out Cold. The fighter’s status stays the same.";
    if (face <= 5)
        return "In Recovery. The fighter misses the rest of the cycle.";
    return "The fighter leaves with all their equipment. You get no refund.";
}
function replacement(decision: Decision) {
    return decision === "accept"
        ? "Replacement accepted."
        : decision === "decline"
          ? "Replacement declined."
          : "";
}
function ReceiptCard({
    receipt,
    href,
    correcting,
}: {
    receipt: Receipt;
    href: string;
    correcting: boolean;
}) {
    return (
        <Card
            header={
                <SectionHeading level={2} variant="card">
                    {correcting ? "Previous injury" : "Injury recorded"}
                </SectionHeading>
            }
        >
            <Stack>
                <RollResult
                    dice="D6"
                    total={receipt.face}
                    faces={[receipt.face]}
                    description={receipt.result}
                />
                {receipt.decision && (
                    <Text variant="body">{replacement(receipt.decision)}</Text>
                )}
                {receipt.ended && (
                    <Text variant="body">
                        The alliance ended without a break fee.
                    </Text>
                )}
                {!correcting && (
                    <ButtonLink
                        href={
                            href + "?correct=" + encodeURIComponent(receipt.key)
                        }
                    >
                        Correct injury
                    </ButtonLink>
                )}
            </Stack>
        </Card>
    );
}

export function Injury(props: InjuryProps) {
    const { receipt, correction, href, available, last } = props;
    const draftKey = [
        props.recoveryKey,
        "roll",
        props.revision,
        correction,
    ].join(":");
    const [roll, setRoll] = useState(() => restore(draftKey, props));
    const [recording, setRecording] = useState(
        !receipt || !!correction || !!roll.face,
    );
    const [rolling, setRolling] = useState(false);
    const [problem, setProblem] = useState("");
    const navigate =
        props.onNavigate ?? ((url: string) => location.assign(url));
    function discard() {
        try {
            sessionStorage.removeItem(draftKey);
        } catch {
            // A stale draft cannot match a later injury revision.
        }
    }
    const form = useWorkflowForm({
        values: {
            request_key: props.requestKey,
            intent: "save",
            revision: props.revision,
            correction,
            face: "",
            decision: "",
        },
        errors: {},
        csrfToken: props.csrfToken,
        commandHref: href,
        recoveryKey: props.recoveryKey,
        onNavigate: navigate,
        interpret(status, data): WorkflowResult | null {
            const result = decisionResult(
                status,
                data,
                form.values.request_key,
                form.uncertain,
            );
            if (result?.kind === "saved") discard();
            return result;
        },
    });
    const { face, decision, generated } = roll;
    const offer = face === 6 && available;
    const frozen = form.frozen || rolling;
    const saving = form.uncertain;
    const canRecord = props.canRecord && recording;
    const ready = isFace(face) && (!offer || !!decision);
    function update(next: Roll) {
        setProblem("");
        setRoll(next);
        form.clearFeedback();
        try {
            if (next.face)
                sessionStorage.setItem(draftKey, JSON.stringify(next));
            else discard();
        } catch {
            setProblem(
                "Keep this page open until you save. Your browser couldn’t keep a copy of the roll.",
            );
        }
    }
    async function generate() {
        if (frozen || generated) return;
        setRolling(true);
        setProblem("");
        try {
            const { status, data } = await postForm(
                href,
                new URLSearchParams({
                    intent: "roll",
                    revision: props.revision,
                    correction,
                }),
                props.csrfToken,
            );
            if (
                status === 200 &&
                data.outcome === "rolled" &&
                isFace(data.face)
            )
                update({ face: data.face, generated: true, decision: "" });
            else if (fieldErrors(data.errors))
                setProblem(Object.values(data.errors).flat().join(" "));
            else throw new Error();
        } catch {
            setProblem(
                "The roll could not be loaded. Check your connection or record a physical roll.",
            );
        } finally {
            setRolling(false);
        }
    }
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (saving) {
            void form.submit(new URLSearchParams());
            return;
        }
        if (frozen || !canRecord || !ready) return;
        void form.submit(
            new URLSearchParams({
                ...form.values,
                face: String(face),
                decision: offer ? decision : "",
            }),
            new URLSearchParams({
                face: String(face),
                decision: offer ? decision : "",
            }),
        );
    }
    const saved = form.recoveredSubmission?.labels;
    const savedFace = Number(saved?.get("face")) || face;
    const savedDecision = saved?.get("decision") ?? decision;
    const title = form.conflicted
        ? "Review injury changes"
        : saving
          ? "Confirm the earlier save"
          : correction
            ? "Correct injury"
            : "Delegation injury";
    return (
        <WorkflowPage
            title={title}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        {
                            label: props.gangName,
                            href: frozen ? undefined : props.gangHref,
                        },
                        {
                            label: props.ally,
                            href:
                                frozen || receipt?.ended
                                    ? undefined
                                    : props.allianceHref,
                        },
                        { label: props.name },
                    ]}
                />
            }
            actions={
                !frozen && (
                    <FormActions>
                        <Button
                            variant="ghost"
                            onClick={() => {
                                discard();
                                navigate(
                                    correction
                                        ? href
                                        : receipt?.ended
                                          ? props.gangHref
                                          : props.allianceHref,
                                );
                            }}
                        >
                            {correction ? "Cancel correction" : "Back"}
                        </Button>
                        <ButtonLink href={props.gangHref}>
                            Gang sheet
                        </ButtonLink>
                    </FormActions>
                )
            }
            onSubmit={save}
            footer={
                (saving || canRecord) && (
                    <CommandActions
                        cancelUrl=""
                        workflow={form}
                        submitLabel={
                            form.conflicted
                                ? "Review changes"
                                : saving
                                  ? "Retry save"
                                  : correction
                                    ? "Save correction"
                                    : "Record injury"
                        }
                        submitDisabled={!saving && (!ready || frozen)}
                        onReview={
                            form.conflicted
                                ? () => form.review(href)
                                : undefined
                        }
                    />
                )
            }
        >
            <InlineGroup>
                <SectionHeading level={2}>{props.name}</SectionHeading>
                {props.strong && <Badge color="green">Strong alliance</Badge>}
            </InlineGroup>
            {saving ? (
                <Stack>
                    <RollResult
                        dice="D6"
                        total={savedFace}
                        faces={[savedFace]}
                        description={outcome(savedFace)}
                    />
                    {savedDecision && (
                        <Text variant="body">
                            {replacement(savedDecision as Decision)}
                        </Text>
                    )}
                </Stack>
            ) : (
                <>
                    {receipt && (
                        <ReceiptCard
                            receipt={receipt}
                            href={href}
                            correcting={!!correction}
                        />
                    )}
                    {!recording && props.canRecord && (
                        <Button onClick={() => setRecording(true)}>
                            Record another injury
                        </Button>
                    )}
                    {canRecord && (
                        <Stack as="fieldset" spacing="roomy" disabled={frozen}>
                            {correction && (
                                <Alert tone="warning" dismissible={false}>
                                    Saving replaces the previous result and
                                    reverses its replacement decision.
                                </Alert>
                            )}
                            <FormSection
                                title="Injury roll"
                                description="On 1–2 the fighter is Out Cold. On 3–5 they go into Recovery. On 6 they leave the gang."
                            >
                                {!face && (
                                    <Button
                                        variant="primary"
                                        busy={rolling}
                                        disabled={frozen}
                                        onClick={generate}
                                    >
                                        Roll in Gyrinx
                                    </Button>
                                )}
                                {generated ? (
                                    <RollResult
                                        dice="D6"
                                        total={face}
                                        faces={[face]}
                                        description={outcome(face)}
                                        actions={
                                            <Button
                                                size="sm"
                                                onClick={() =>
                                                    update({
                                                        face: 0,
                                                        generated: false,
                                                        decision: "",
                                                    })
                                                }
                                            >
                                                Record my roll
                                            </Button>
                                        }
                                    />
                                ) : (
                                    <DiceFields
                                        dice="D6"
                                        label="Record my roll"
                                        row={face ? [face] : []}
                                        description={
                                            face ? outcome(face) : undefined
                                        }
                                        disabled={frozen}
                                        change={([value]) =>
                                            update({
                                                face: value,
                                                generated: false,
                                                decision: "",
                                            })
                                        }
                                    />
                                )}
                            </FormSection>
                            {problem && (
                                <Alert tone="warning" dismissible={false}>
                                    {problem}
                                </Alert>
                            )}
                            {offer && (
                                <RadioCards
                                    legend="Take a replacement?"
                                    description="Your Strong alliance gives you one chance to replace a departing fighter. Declining uses that chance."
                                >
                                    <RadioCard
                                        name="replacement"
                                        value="accept"
                                        checked={decision === "accept"}
                                        label="Accept replacement"
                                        description="Add a new fighter with the same starting equipment for free."
                                        onChange={() =>
                                            update({
                                                ...roll,
                                                decision: "accept",
                                            })
                                        }
                                    />
                                    <RadioCard
                                        name="replacement"
                                        value="decline"
                                        checked={decision === "decline"}
                                        label="Decline replacement"
                                        description="No new fighter joins the gang."
                                        onChange={() =>
                                            update({
                                                ...roll,
                                                decision: "decline",
                                            })
                                        }
                                    />
                                </RadioCards>
                            )}
                            {face === 6 && last && (
                                <Alert tone="warning" dismissible={false}>
                                    {offer && decision === "accept"
                                        ? "The replacement keeps the alliance active."
                                        : offer && !decision
                                          ? "This is your last delegate. Declining ends the alliance without a break fee."
                                          : "Your last delegate leaves. The alliance ends without a break fee."}
                                </Alert>
                            )}
                        </Stack>
                    )}
                </>
            )}
        </WorkflowPage>
    );
}
