import {
    Alert,
    Button,
    Checkbox,
    Dialog,
    FieldErrorSummary,
    FieldErrors,
    FormSection,
    InlineGroup,
    RadioGroup,
    RadioOption,
    Stack,
    Text,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import type { Outcome } from "./battle";
import type { BattleState } from "./useBattle";

function WinnerChoices({
    state,
    outcome,
}: {
    state: BattleState;
    outcome: Outcome;
}) {
    const { form, winners, setWinners } = state;
    const result = form.values.result;
    const errors = form.errors.winners ?? [];
    return (
        <FormSection boxed>
            <RadioGroup legend={outcome.result.label}>
                {outcome.result.options.map((option) => (
                    <RadioOption
                        key={option.value}
                        name="result"
                        value={option.value}
                        label={option.label}
                        disabled={form.frozen}
                        checked={result === option.value}
                        onChange={() => {
                            form.clearFieldError("result");
                            form.clearFieldError("winners");
                            form.setValues({
                                ...form.values,
                                result: option.value,
                            });
                        }}
                    />
                ))}
                {!!form.errors.result?.length && (
                    <FieldErrors errors={form.errors.result} />
                )}
            </RadioGroup>
            {(result === "winners" || errors.length > 0) && (
                <Stack
                    as="fieldset"
                    spacing="compact"
                    aria-invalid={!!errors.length}
                    aria-describedby={
                        errors.length ? "winner-errors" : undefined
                    }
                >
                    <Text as="legend" variant="small-label">
                        {outcome.winners.label}
                    </Text>
                    {outcome.winners.options.map(({ value, label }) => (
                        <label
                            key={value}
                            className="flex min-h-9 cursor-pointer items-center gap-2"
                        >
                            <Checkbox
                                name="winners"
                                value={value}
                                checked={winners.includes(value)}
                                disabled={form.frozen}
                                onChange={(event) => {
                                    form.clearFieldError("winners");
                                    setWinners(
                                        event.target.checked
                                            ? [...winners, value]
                                            : winners.filter(
                                                  (id) => id !== value,
                                              ),
                                    );
                                }}
                            />
                            <Text as="span" variant="small">
                                {label}
                            </Text>
                        </label>
                    ))}
                    {!!errors.length && (
                        <FieldErrors id="winner-errors" errors={errors} />
                    )}
                </Stack>
            )}
        </FormSection>
    );
}

function Latest({ latest }: { latest: BattleState["latest"] }) {
    if (!latest) return null;
    return (
        <Alert dismissible={false} title="Latest battle">
            {latest.title} · {latest.date} · {latest.resultLabel}
            {latest.archived ? " · Archived" : ""}
        </Alert>
    );
}

export function BattleDialog({ state }: { state: BattleState }) {
    const { page, form, action, latest } = state;
    const archive = action === "archive";
    const label = archive ? "Archive battle" : "Record outcome";
    return (
        <Dialog
            title={archive ? `Archive ${page.title}?` : label}
            lead={archive ? page.campaign : page.title}
            returnFocusId={archive ? "battle-archive" : "battle-record"}
            onDismiss={state.dismiss}
            pending={form.frozen}
            onSubmit={(event) => {
                event.preventDefault();
                if (!form.conflicted) state.send(action);
            }}
            footer={
                <CommandActions
                    cancelUrl=""
                    workflow={form}
                    submitLabel={
                        latest
                            ? "Review battle"
                            : form.uncertain
                              ? "Retry save"
                              : label
                    }
                    variant={
                        latest ? "default" : archive ? "danger" : "success"
                    }
                    onDismiss={form.uncertain ? undefined : state.dismiss}
                    onReview={latest ? state.review : undefined}
                    inlineFields={archive ? [] : ["result", "winners"]}
                />
            }
        >
            <Stack>
                {archive ? (
                    <FormSection boxed title="What happens to this battle">
                        <Text variant="small">
                            The battle will move to Archived battles. You can
                            restore it there or from this page.
                        </Text>
                        <Text variant="small">
                            Saved crews, reports, dice rolls and gang history
                            will be kept. Applied rewards, injuries and stake
                            transfers will stay in effect.
                        </Text>
                    </FormSection>
                ) : (
                    page.outcome && (
                        <WinnerChoices state={state} outcome={page.outcome} />
                    )
                )}
                <Latest latest={latest} />
            </Stack>
        </Dialog>
    );
}

export function BattleFeedback({ state }: { state: BattleState }) {
    const { form, action, latest } = state;
    if (state.dialog || (!form.hasErrors && !form.uncertain)) return null;
    const winners = form.recoveredSubmission?.labels.getAll("winner") ?? [];
    return (
        <Stack spacing="compact">
            <Latest latest={latest} />
            {winners.length > 0 && (
                <Text variant="small">
                    Selected winners · {winners.join(", ")}
                </Text>
            )}
            <InlineGroup>
                <FieldErrorSummary
                    aria-label="Save errors"
                    ref={form.summary}
                    messages={[form.notice, ...Object.values(form.errors)]}
                />
                {latest ? (
                    <Button onClick={state.review} size="sm">
                        Review battle
                    </Button>
                ) : (
                    form.uncertain && (
                        <Button
                            onClick={() => state.send(action)}
                            size="sm"
                            busy={form.pending}
                            disabled={form.pending}
                        >
                            Retry save
                        </Button>
                    )
                )}
            </InlineGroup>
        </Stack>
    );
}
