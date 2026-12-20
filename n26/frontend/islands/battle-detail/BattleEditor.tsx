import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import { savedBattle, type BattleReceipt } from "./readBattle";
import { fieldErrors } from "../../http/command";
import {
    CycleNavigator,
    readCycleOptions,
    type CycleOptions,
} from "./CycleNavigator";
import {
    BattleScenario,
    type BattleScenarioProps,
} from "../../scenarios/BattleScenario";
import {
    Text,
    Alert,
    Breadcrumbs,
    Button,
    Checkbox,
    Field,
    FieldErrorSummary,
    FormActions,
    FormSection,
    Input,
    InlineGroup,
    NativeSelect,
    WorkflowPage,
    useWorkflowForm,
    Stack,
} from "../../ui";

type Choice = { value: string; label: string };
export type BattleEditorProps = {
    pageTitle: string;
    detailKey: string;
    campaignName: string;
    campaignHref: string;
    heading: string;
    editing: boolean;
    archived?: boolean;
    action: string;
    commandHref: string;
    back: string;
    csrfToken: string;
    values: Record<string, string>;
    draft?: Record<string, string>;
    choices: Record<string, Choice[]>;
    labels: Record<string, string>;
    errors: Record<string, string[]>;
    initialConflict: boolean;
    current: { revision: number; scenario: string; date: string } | null;
    recoveryKey: string;
    cycles: CycleOptions | null;
    cycleOptionsHref: string;
    scenario: BattleScenarioProps | null;
    onNavigate?: (url: string) => void;
    onReload?: () => void;
};
function identities(value: string | undefined): string[] {
    try {
        const parsed: unknown = JSON.parse(value ?? "[]");
        return Array.isArray(parsed) &&
            parsed.every((item) => typeof item === "string")
            ? parsed
            : [];
    } catch {
        return [];
    }
}
export function BattleEditor(
    props: BattleEditorProps & {
        onSaved: (receipt: BattleReceipt) => void;
        onBack?: (draft: BattleEditorProps["values"]) => void;
        focusHeading?: boolean;
        loading?: boolean;
        saved?: boolean;
    },
) {
    const heading = useRef<HTMLHeadingElement>(null);
    const receipt = useRef<BattleReceipt | null>(null);
    useLayoutEffect(() => {
        if (props.focusHeading) heading.current?.focus({ preventScroll: true });
        const id = window.location.hash.slice(1);
        if (id === "outcome" || id === "stakes")
            document.getElementById(id)?.scrollIntoView?.();
    }, [props.focusHeading]);
    const [current, setCurrent] = useState(props.current);
    const [reviewUrl, setReviewUrl] = useState(props.action);
    const [scenarioBusy, setScenarioBusy] = useState(false);
    const [cycleBusy, setCycleBusy] = useState(false);
    const form = useWorkflowForm({
        ...props,
        values: props.draft ?? props.values,
        commandHref: props.commandHref + "?inline=1",
        onComplete() {
            if (receipt.current) props.onSaved(receipt.current);
        },
        optionalRecoveryFields: Object.keys(props.values).filter(
            (name) =>
                ![
                    "request_key",
                    "scenario",
                    "date",
                    "gangs",
                    ...(props.editing ? ["revision", "result", "winners"] : []),
                ].includes(name),
        ),
        interpret(status, data) {
            if (
                status === 200 &&
                savedBattle(data, props, form.values.request_key)
            ) {
                receipt.current = data;
                return { kind: "completed" };
            }
            if (
                status === 409 &&
                data.code === "revision_conflict" &&
                fieldErrors(data.errors) &&
                data.current &&
                typeof data.current === "object" &&
                "scenario" in data.current &&
                typeof data.current.scenario === "string"
            ) {
                setCurrent(data.current as BattleEditorProps["current"]);
                if (typeof data.reviewUrl === "string")
                    setReviewUrl(data.reviewUrl);
                return { kind: "conflict", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const { values, errors, setValues } = form;
    const back = useEffectEvent(() => {
        if (
            props.loading ||
            !props.editing ||
            location.pathname !== props.back ||
            !props.onBack
        )
            return;
        if (form.frozen) {
            // A browser Back must not detach the only retry for an unresolved edit.
            history.pushState(
                { ...history.state, htmx: false, battleFrom: props.back },
                "",
                props.action,
            );
            return;
        }
        props.onBack(values);
    });
    useLayoutEffect(() => {
        window.addEventListener("popstate", back);
        return () => window.removeEventListener("popstate", back);
    }, []);
    const [navigatorOptions, setNavigatorOptions] = useState(props.cycles);
    const [matchedOptions, setMatchedOptions] = useState(
        values.date === props.values.date ? props.cycles : null,
    );
    const dateMatch = matchedOptions?.matchingValue;
    const cycleMatchedDate = useRef(
        !!dateMatch && values.cycle === JSON.stringify(dateMatch),
    );
    const [manualCycle, setManualCycle] = useState(
        (props.editing || form.recovered || form.hasErrors) &&
            (!dateMatch || values.cycle !== JSON.stringify(dateMatch)),
    );
    const [lookup, setLookup] = useState<{
        date: string;
        follow: boolean;
    } | null>(() =>
        (form.recovered || props.draft) &&
        props.cycles?.configured &&
        values.date &&
        values.date !== props.values.date
            ? { date: values.date, follow: false }
            : null,
    );
    const [matchNotice, setMatchNotice] = useState("");
    const matching = lookup !== null && !form.frozen;
    useEffect(() => {
        if (!lookup || form.frozen) return;
        const controller = new AbortController();
        void readCycleOptions(
            props.cycleOptionsHref,
            { date: lookup.date },
            controller.signal,
        )
            .then((options) => {
                if (controller.signal.aborted) return;
                setMatchedOptions(options);
                if (!options.matchingValue) {
                    setMatchNotice("No cycle matches this date.");
                    if (lookup.follow && cycleMatchedDate.current) {
                        setValues((current) => ({ ...current, cycle: "null" }));
                        cycleMatchedDate.current = false;
                    }
                } else if (lookup.follow) {
                    setNavigatorOptions(options);
                    const cycle = JSON.stringify(options.matchingValue);
                    cycleMatchedDate.current = true;
                    setValues((current) => ({ ...current, cycle }));
                }
            })
            .catch(() => {
                if (!controller.signal.aborted)
                    setMatchNotice(
                        "Could not check the cycle for this date. Choose a cycle or change the date to try again.",
                    );
            })
            .finally(() => {
                if (!controller.signal.aborted) setLookup(null);
            });
        return () => controller.abort();
    }, [lookup, form.frozen, props.cycleOptionsHref, setValues]);

    function change(name: string, value: string) {
        form.clearFieldError(name);
        setValues((current) => ({ ...current, [name]: value }));
    }

    function changeDate(date: string) {
        change("date", date);
        setMatchedOptions(null);
        setMatchNotice("");
        setLookup(
            props.cycles?.configured && date
                ? { date, follow: !manualCycle }
                : null,
        );
    }
    function resetToMatch() {
        if (!dateMatch) return;
        setManualCycle(false);
        setNavigatorOptions(matchedOptions);
        const cycle = JSON.stringify(dateMatch);
        cycleMatchedDate.current = true;
        change("cycle", cycle);
    }
    const navigate = (url: string) =>
        (props.onNavigate ?? ((href) => window.location.assign(href)))(url);
    const scenarioKeys = props.scenario
        ? [
              ...props.scenario.tables.map((table) => table.key),
              ...(props.scenario.sideJobKeys ?? []),
          ]
        : [];
    const fields = new Set([
        "scenario",
        "date",
        "result",
        "stake",
        "stake_awarded_to",
    ]);
    const count = Object.values(errors).flat().length;
    const grouped = ["gangs", "winners"];
    const general = Object.entries(errors)
        .filter(
            ([name]) =>
                !(
                    (fields.has(name) && name in values) ||
                    grouped.includes(name) ||
                    (name === "cycle" && navigatorOptions?.configured)
                ),
        )
        .flatMap(([, messages]) => messages);
    const globalFeedback = !!(general.length || form.notice);
    const firstGroup = globalFeedback
        ? undefined
        : grouped.find((key) => errors[key]?.length);
    useEffect(() => {
        if (globalFeedback || firstGroup) return;
        const name = Object.keys(errors).find((key) => errors[key]?.length);
        if (name) {
            const input = document.getElementById("battle-" + name);
            input?.focus({ preventScroll: true });
            input?.scrollIntoView?.({ block: "center" });
        }
    }, [errors, globalFeedback, firstGroup]);
    const participants = identities(values.gangs);
    function checkboxList(name: "gangs" | "winners", label: string) {
        const selected = identities(values[name]);
        // A removed participant must remain visible until cleared as a winner.
        const choices = (props.choices[name] ?? []).filter(
            (choice) =>
                name === "gangs" ||
                participants.includes(choice.value) ||
                selected.includes(choice.value),
        );
        const problem = errors[name]?.length
            ? "battle-" + name + "-errors"
            : undefined;
        return (
            <Stack spacing="compact" as="fieldset">
                <Text as="legend" variant="emphasis">
                    {label}
                </Text>
                {problem && (
                    <FieldErrorSummary
                        aria-label="Battle save errors"
                        ref={firstGroup === name ? form.summary : undefined}
                        id={problem}
                        className="scroll-mt-24"
                        messages={[errors[name]]}
                    />
                )}
                {choices.map((choice) => (
                    <label
                        key={choice.value}
                        className="flex min-h-11 items-center gap-3"
                    >
                        <Checkbox
                            aria-describedby={problem}
                            aria-invalid={problem ? true : undefined}
                            checked={selected.includes(choice.value)}
                            onChange={(event) =>
                                change(
                                    name,
                                    JSON.stringify(
                                        event.target.checked
                                            ? [...selected, choice.value]
                                            : selected.filter(
                                                  (id) => id !== choice.value,
                                              ),
                                    ),
                                )
                            }
                        />
                        {choice.label}
                        {name === "winners" &&
                            !participants.includes(choice.value) && (
                                <Text as="span" variant="supporting">
                                    No longer participating
                                </Text>
                            )}
                    </label>
                ))}
                {!choices.length && (
                    <Text variant="supporting">
                        {name === "gangs"
                            ? "No gangs in this campaign yet."
                            : "Choose participants above to name a winner."}
                    </Text>
                )}
            </Stack>
        );
    }
    function select(name: string) {
        return (
            name in values && (
                <Field
                    label={props.labels[name]}
                    htmlFor={`battle-${name}`}
                    errors={errors[name]}
                >
                    <NativeSelect
                        name={name}
                        value={values[name]}
                        onChange={(event) => change(name, event.target.value)}
                    >
                        {(props.choices[name] ?? []).map((choice) => {
                            const removed =
                                name === "stake_awarded_to" &&
                                choice.value !== "" &&
                                !participants.includes(choice.value);
                            if (removed && choice.value !== values[name])
                                return null;
                            return (
                                <option key={choice.value} value={choice.value}>
                                    {removed
                                        ? choice.label +
                                          " (no longer participating)"
                                        : choice.label}
                                </option>
                            );
                        })}
                    </NativeSelect>
                </Field>
            )
        );
    }
    return (
        <WorkflowPage
            title={props.heading}
            headingRef={heading}
            method="post"
            noValidate
            action={props.action}
            lead={
                props.editing
                    ? undefined
                    : "Record the battle before you play, then choose crews from its page. A participating player or the arbitrator records the outcome after the game."
            }
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "Campaigns", href: "/n26/campaigns/" },
                        { label: props.campaignName, href: props.campaignHref },
                        { label: props.heading },
                    ]}
                />
            }
            onSubmit={(event) => {
                if (
                    props.loading ||
                    scenarioBusy ||
                    cycleBusy ||
                    matching ||
                    (props.archived && !form.uncertain)
                ) {
                    event.preventDefault();
                    return;
                }
                void form.save(event);
            }}
            inert={props.loading}
            aria-busy={form.pending || props.loading}
            footer={
                <FormActions issueCount={form.frozen ? 0 : count}>
                    <InlineGroup>
                        {form.notice && (
                            <Button
                                variant="ghost"
                                disabled={form.pending || props.loading}
                                onClick={(event) => {
                                    const element = event.currentTarget.form;
                                    if (element)
                                        form.recoverAt(location.href, element);
                                }}
                            >
                                Reload form
                            </Button>
                        )}
                        <Button
                            variant="ghost"
                            busy={
                                !!props.loading &&
                                !props.saved &&
                                !form.conflicted
                            }
                            disabled={
                                props.loading ||
                                form.pending ||
                                (form.uncertain && !form.conflicted)
                            }
                            onClick={() =>
                                form.conflicted
                                    ? form.review(props.back)
                                    : navigate(props.back)
                            }
                        >
                            Cancel
                        </Button>
                        {form.conflicted ? (
                            <Button
                                variant="primary"
                                busy={props.loading}
                                onClick={() => form.review(reviewUrl)}
                            >
                                Review current battle
                            </Button>
                        ) : (
                            <Button
                                type="submit"
                                busy={form.pending || props.saved}
                                variant="success"
                                disabled={
                                    props.loading ||
                                    form.pending ||
                                    scenarioBusy ||
                                    cycleBusy ||
                                    matching ||
                                    (props.archived && !form.uncertain)
                                }
                            >
                                {form.uncertain
                                    ? "Retry save"
                                    : props.editing
                                      ? "Save changes"
                                      : "Record battle"}
                            </Button>
                        )}
                    </InlineGroup>
                </FormActions>
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {Object.entries(values)
                .filter(
                    ([name]) =>
                        !fields.has(name) && !scenarioKeys.includes(name),
                )
                .map(([name, value]) => (
                    <input key={name} type="hidden" name={name} value={value} />
                ))}
            {globalFeedback && (
                <Alert
                    tone="error"
                    dismissible={false}
                    ref={form.summary}
                    tabIndex={-1}
                    aria-label="Battle save errors"
                >
                    {[...general, ...(form.notice ? [form.notice] : [])].map(
                        (message, index) => (
                            <p key={index}>{message}</p>
                        ),
                    )}
                </Alert>
            )}
            {form.conflicted && current && (
                <Alert tone="warning" dismissible={false}>
                    <Text variant="emphasis">Current battle</Text>
                    <p>
                        {current.scenario} · {current.date}
                    </p>
                    <Text variant="small">
                        Your draft remains below. Review the current battle
                        before making another change.
                    </Text>
                </Alert>
            )}
            {props.archived && (
                <Alert tone="warning" dismissible={false}>
                    This battle is archived. You can retry an unresolved save.
                    Restore the battle before making another change.
                </Alert>
            )}
            <Stack
                as="fieldset"
                spacing="spacious"
                disabled={form.frozen || props.archived || props.loading}
            >
                <FormSection boxed title="Battle">
                    <Field
                        label="Name"
                        htmlFor="battle-scenario"
                        errors={errors.scenario}
                    >
                        <Input
                            name="scenario"
                            maxLength={200}
                            required={props.editing}
                            value={values.scenario}
                            onChange={(event) =>
                                change("scenario", event.target.value)
                            }
                        />
                    </Field>
                    <Field
                        label="Date *"
                        htmlFor="battle-date"
                        errors={errors.date}
                    >
                        <Input
                            name="date"
                            type="date"
                            disabled={cycleBusy}
                            required
                            value={values.date}
                            onChange={(event) => changeDate(event.target.value)}
                        />
                    </Field>
                    {navigatorOptions?.configured && (
                        <CycleNavigator
                            key={JSON.stringify(
                                navigatorOptions.adjacent?.anchor ??
                                    navigatorOptions.matchingValue,
                            )}
                            initial={navigatorOptions}
                            value={values.cycle ?? "null"}
                            onChange={(value) => {
                                setManualCycle(true);
                                change("cycle", value);
                            }}
                            onResetToMatch={
                                manualCycle && dateMatch
                                    ? resetToMatch
                                    : undefined
                            }
                            matching={matching}
                            matchNotice={matchNotice}
                            readUrl={props.cycleOptionsHref}
                            errors={errors.cycle}
                            onBusyChange={setCycleBusy}
                        />
                    )}
                    {checkboxList("gangs", "Participants")}
                </FormSection>
                {props.scenario && (
                    <FormSection boxed title="Scenario">
                        <BattleScenario
                            {...props.scenario}
                            disabled={form.frozen}
                            valueRolls={Object.fromEntries(
                                scenarioKeys.map((key) => [
                                    key,
                                    values[key] ?? "",
                                ]),
                            )}
                            onRollsChange={(rolls) =>
                                form.setValues((current) => ({
                                    ...current,
                                    ...Object.fromEntries(
                                        scenarioKeys.map((key) => [
                                            key,
                                            rolls[key] ?? "",
                                        ]),
                                    ),
                                }))
                            }
                            onBusyChange={setScenarioBusy}
                        />
                    </FormSection>
                )}

                {props.editing && (
                    <>
                        {"stake" in values && (
                            <div id="stakes" className="scroll-mt-24">
                                <FormSection boxed title="Stakes">
                                    <Text variant="supporting">
                                        Record the stake before or after the
                                        battle. Saving gives it to the gang you
                                        select. A correction moves it only while
                                        that gang still holds it.
                                    </Text>
                                    {select("stake")}
                                    {select("stake_awarded_to")}
                                </FormSection>
                            </div>
                        )}
                        <div id="outcome" className="scroll-mt-24">
                            <FormSection boxed title="After the game">
                                <Text variant="supporting">
                                    Record the outcome once the battle is
                                    played. Saving does not change credits, XP
                                    or injuries.
                                </Text>
                                {select("result")}
                                <Text variant="supporting">
                                    Choose the winning gangs. Leave these boxes
                                    clear for a draw or an outcome you have yet
                                    to record.
                                </Text>
                                {checkboxList("winners", "Winning gangs")}
                            </FormSection>
                        </div>
                    </>
                )}
            </Stack>
        </WorkflowPage>
    );
}
