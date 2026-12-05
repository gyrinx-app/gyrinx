import {
    useEffect,
    useMemo,
    useRef,
    useState,
    type ComponentProps,
    type ReactNode,
} from "react";
import { fieldErrors } from "../../http/command";
import {
    Stack,
    Text,
    SectionHeading,
    Alert,
    Breadcrumbs,
    Card,
    Button,
    Dialog,
    DateInput,
    Field,
    FieldDescription,
    FieldErrors,
    FormActions,
    FlowProgress,
    Icon,
    Input,
    NativeSelect,
    RadioCard,
    RadioCards,
    Table,
    Textarea,
    Toggle,
    WorkflowPage,
    useWorkflowForm,
} from "../../ui";
import {
    restorePlanDraft,
    retainPlanDraft,
    clearPlanDraft,
    confirmPhaseDeletion,
} from "./planState";
import { PlanSteps } from "./PlanSteps";
import { TimelineEditor, timelineFields } from "./TimelineEditor";
import { SetupDraft, setupDraft } from "./SetupDraft";
import { RewardSettings } from "./RewardSettings";
import { normalizeRewards, validRewardAmounts } from "./rewardData";
import {
    restoreSetupDraft,
    retainSetupDraft,
    setupDraftKey,
    setupStageHref,
} from "./setupState";
import { isPageEditor, type Editor, type Phase } from "./types";

function definitionChoices(value: unknown, fallback: Phase[]): Phase[] {
    const isDefinition = (
        item: unknown,
    ): item is Record<string, unknown> & { id: string; name: string } =>
        !!item &&
        typeof item === "object" &&
        "id" in item &&
        typeof item.id === "string" &&
        "name" in item &&
        typeof item.name === "string";
    const choices: Phase[] =
        Array.isArray(value) && value.every(isDefinition)
            ? value.map((item) => ({
                  id: item.id,
                  phaseId: item.id,
                  name: item.name,
                  description:
                      typeof item.description === "string"
                          ? item.description
                          : "",
                  effects: typeof item.effects === "string" ? item.effects : "",
                  rewards: normalizeRewards(item.rewards),
                  count: 0,
                  editHref: "",
                  duplicateHref: "",
                  deleteHref: "",
              }))
            : fallback;
    return Array.from(
        new Map(
            choices.map((phase) => [
                phase.phaseId ?? phase.id,
                { ...phase, id: phase.phaseId ?? phase.id },
            ]),
        ).values(),
    );
}

const visible: Record<string, string[]> = {
    ...timelineFields,
    setup: [
        "template_id",
        "mode",
        "current_number",
        "date_mode",
        "date_start",
        "cycle_interval",
        "cycle_unit",
    ],
    cycle: [
        "phase_id",
        "custom_name",
        "starts_on",
        "ends_on",
        "description",
        "effects",
    ],
    phase: ["name", "description", "effects"],
    "add-phase": ["name", "description", "effects"],
    "duplicate-phase": timelineFields["duplicate-phase"],
    "delete-phase": ["current_choice"],
    "delete-cycle": ["current_choice"],
    start: ["start_target"],
    plan: [
        "mode",
        "number_cycles_by_phase",
        "date_mode",
        "date_start",
        "cycle_interval",
        "cycle_unit",
    ],
    pattern: ["steps"],
};

function EditorFrame({
    page,
    back,
    footer,
    breadcrumb,
    busy,
    ...props
}: ComponentProps<typeof Dialog> & {
    page: boolean;
    back: string;
    footer: ReactNode;
    breadcrumb?: ReactNode;
    busy?: boolean;
}) {
    const heading = useRef<HTMLHeadingElement>(null);
    useEffect(() => {
        if (page) heading.current?.focus({ preventScroll: true });
    }, [page]);
    if (!page)
        return (
            <Dialog {...props}>
                {props.children}
                {footer}
            </Dialog>
        );
    return (
        <WorkflowPage
            title={props.title}
            lead={props.lead}
            headingRef={heading}
            breadcrumb={
                breadcrumb ?? (
                    <Breadcrumbs
                        items={[
                            { label: "Phases & cycles", href: back },
                            { label: props.title },
                        ]}
                    />
                )
            }
            {...props.formProps}
            onSubmit={props.onSubmit}
            aria-busy={busy}
            footer={footer}
        >
            <Stack spacing="roomy">{props.children}</Stack>
        </WorkflowPage>
    );
}

export function ScheduleEditor({
    editor,
    phases,
    onNavigate,
    onReload,
    navigation,
    breadcrumb,
}: {
    editor: Editor;
    phases: Phase[];
    onNavigate?: (url: string) => void;
    onReload?: () => void;
    breadcrumb?: ReactNode;
    navigation?: {
        pending: boolean;
        error: string;
        retry: () => void;
        setGuard: (value: boolean) => void;
    };
}) {
    const [confirmed, setConfirmed] = useState(false);
    const [current, setCurrent] = useState(editor.current);
    const [reviewUrl, setReviewUrl] = useState(editor.back);
    const setupCompleted = useRef(false);
    const definitionPhases = definitionChoices(
        editor.context.definitionPhases,
        phases,
    );
    const planning = ["plan", "pattern"].includes(editor.kind);
    const [planDraft] = useState(() =>
        restorePlanDraft(editor, definitionPhases),
    );
    const [initialValues] = useState(() => ({
        ...(planning ? planDraft.values : restoreSetupDraft(editor)),
    }));
    const form = useWorkflowForm({
        ...editor,
        values: initialValues,
        optionalRecoveryFields: [
            "number_cycles_by_phase",
            "date_start",
            "cycle_interval",
            "cycle_unit",
            "date_mode",
            "shift_later",
            "setup_definition",
            "no_current",
            "current_choice",
            "start_target",
            "clear_dates",
            "after_occurrence_id",
        ],
        onNavigate,
        onReload,
        interpret(status, data) {
            if (status === 200 && typeof data.nextUrl === "string") {
                setupCompleted.current = true;
                confirmPhaseDeletion(editor, form.values, data.revision);
                if (planning) clearPlanDraft(editor);
                if (editor.kind === "setup") {
                    try {
                        sessionStorage.removeItem(setupDraftKey(editor));
                    } catch {
                        /* Confirmed saves do not depend on browser storage. */
                    }
                }
                if (navigation) setConfirmed(true);
                return { kind: "saved", nextUrl: data.nextUrl };
            }
            if (
                status === 409 &&
                data.code === "revision_conflict" &&
                fieldErrors(data.errors) &&
                data.current &&
                typeof data.current === "object" &&
                "cycle" in data.current &&
                typeof data.current.cycle === "string"
            ) {
                setCurrent(data.current as Editor["current"]);
                if (typeof data.reviewUrl === "string")
                    setReviewUrl(data.reviewUrl);
                return { kind: "conflict", errors: data.errors };
            }
            if (
                (status === 422 ||
                    (status === 409 && data.code === "request_key_conflict")) &&
                fieldErrors(data.errors)
            )
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const { values, errors } = form;
    useEffect(() => {
        if (editor.kind === "setup" && !setupCompleted.current && !form.frozen)
            retainSetupDraft(editor, values);
    }, [editor, values, form.frozen]);
    const noCurrent =
        values.no_current === "on" || values.no_current === "True";
    const currentNumber = values.current_number || "1";
    const byPhase = values.number_cycles_by_phase === "phase";
    const currentSetupNumber = () => {
        if (!byPhase) return currentNumber;
        const steps = setupDraft(values.setup_definition)?.steps ?? [];
        const length = steps.reduce((total, step) => total + step.count, 0);
        let offset = Number(currentNumber) - 1;
        if (!length || !Number.isInteger(offset) || offset < 0)
            return currentNumber;
        const repeat = Math.floor(offset / length);
        offset %= length;
        for (const [index, step] of steps.entries()) {
            if (offset < step.count)
                return `${repeat * steps.length + index + 1}.${offset + 1}`;
            offset -= step.count;
        }
        return currentNumber;
    };
    const shiftContext = editor.context.shiftLater as
        { endsOn: string; followingOn: string } | undefined;
    const shiftDaysFor = (end: string) => {
        if (!shiftContext || !end) return 0;
        const endTime = Date.parse(`${end}T00:00:00Z`);
        return shiftContext.endsOn
            ? (endTime - Date.parse(`${shiftContext.endsOn}T00:00:00Z`)) /
                  86400000
            : Math.max(
                  0,
                  (endTime +
                      86400000 -
                      Date.parse(`${shiftContext.followingOn}T00:00:00Z`)) /
                      86400000,
              );
    };
    const shiftDays = shiftDaysFor(values.ends_on);
    const shiftLater =
        values.shift_later === "on" || values.shift_later === "True";
    const [validPhaseDetails, setValidPhaseDetails] = useState(true);
    const routeStage = Number(editor.context.setupStage ?? 1);
    const [setupNavigation, setSetupNavigation] = useState({
        routeStage,
        step: routeStage,
    });
    const setupStep =
        setupNavigation.routeStage === routeStage
            ? setupNavigation.step
            : routeStage;
    // The destination step must render before history restores its scroll position.
    if (setupNavigation.routeStage !== routeStage)
        setSetupNavigation({ routeStage, step: routeStage });
    const setupStage = form.frozen ? 3 : setupStep;
    const definition = useMemo(
        () =>
            editor.kind === "setup"
                ? setupDraft(values.setup_definition ?? "")
                : null,
        [editor.kind, values.setup_definition],
    );
    const invalidRewardPhase =
        !form.uncertain && setupStage > 1
            ? definition?.phases.find(
                  (phase) => !validRewardAmounts(phase.details.rewards),
              )
            : undefined;
    const stageHref = (stage: number) => setupStageHref(editor.action, stage);
    const goToStage = (stage: number) => {
        setSetupNavigation({ routeStage, step: stage });
        (onNavigate ?? ((href: string) => window.location.assign(href)))(
            stageHref(stage),
        );
    };
    const previousSetupStage = useRef(setupStage);
    useEffect(() => {
        if (
            editor.kind === "setup" &&
            previousSetupStage.current !== setupStage
        ) {
            document
                .getElementById("cycle-setup-step")
                ?.focus({ preventScroll: true });
        }
        previousSetupStage.current = setupStage;
    }, [editor.kind, setupStage]);
    const modeDrafts = useRef<Record<string, string>>({
        ...planDraft.modes,
        [values.mode]: values.steps,
    });
    useEffect(() => {
        if (planning && !setupCompleted.current && !form.frozen)
            retainPlanDraft(
                editor,
                values,
                { ...modeDrafts.current, [values.mode]: values.steps },
                planDraft.baseline,
                planDraft.savedStepCounts,
            );
    }, [editor, values, form.frozen]);
    const setGuard = navigation?.setGuard;
    useEffect(() => {
        setGuard?.(
            form.pending || form.uncertain || confirmed || !validPhaseDetails,
        );
        return () => setGuard?.(false);
    }, [form.pending, form.uncertain, confirmed, validPhaseDetails, setGuard]);
    const unavailable = editor.context.unavailable === true;
    const controlsDisabled =
        form.frozen || unavailable || confirmed || !!navigation?.pending;
    const deletion =
        editor.kind === "delete-phase" || editor.kind === "delete-cycle";
    const currentChoices = (editor.context.currentChoices ?? []) as Array<{
        value: string;
        label: string;
    }>;
    const change = (name: string, value: string) => {
        const changed = { ...values, [name]: value };
        if (
            name === "ends_on" &&
            (!value ||
                (shiftContext &&
                    !shiftContext.endsOn &&
                    shiftDaysFor(value) <= 0))
        )
            changed.shift_later = "";
        form.setValues(changed);
    };
    const datesOnly =
        editor.kind === "cycle" && editor.context.datesOnly === true;
    const fields = new Set(
        editor.kind === "setup"
            ? setupStage === 1
                ? ["template_id"]
                : setupStage === 2
                  ? [
                        "mode",
                        "number_cycles_by_phase",
                        ...(noCurrent ? [] : ["current_number"]),
                        "date_mode",
                        "date_start",
                        "cycle_interval",
                        "cycle_unit",
                    ]
                  : []
            : datesOnly
              ? ["starts_on", "ends_on"]
              : (visible[editor.kind] ?? []),
    );
    const text = (
        name: string,
        label: string,
        options: {
            type?: string;
            required?: boolean;
            min?: string;
            max?: string;
            help?: string;
            describedBy?: string;
        } = {},
    ) => (
        <Field
            label={label}
            htmlFor={`cycle-${name}`}
            errors={errors[name]}
            description={options.help}
        >
            {options.type === "date" ? (
                <DateInput
                    name={name}
                    value={values[name] ?? ""}
                    required={options.required}
                    min={options.min}
                    max={options.max}
                    clearLabel={`Clear ${label.toLowerCase()}`}
                    aria-describedby={options.describedBy}
                    onValueChange={(value) => change(name, value)}
                />
            ) : (
                <Input
                    name={name}
                    value={values[name] ?? ""}
                    type={options.type ?? "text"}
                    required={options.required}
                    min={options.min}
                    max={options.max}
                    onChange={(event) => change(name, event.target.value)}
                />
            )}
        </Field>
    );
    const chooseMode = (mode: string) => {
        if (editor.kind !== "plan") return change("mode", mode);
        modeDrafts.current[values.mode] = values.steps;
        const proposed =
            mode === "repeating"
                ? editor.context.patternSteps
                : editor.context.fixedSteps;
        const steps =
            modeDrafts.current[mode] ??
            (Array.isArray(proposed) ? JSON.stringify(proposed) : values.steps);
        form.setValues({ ...values, mode, steps });
    };
    const mode = (
        <RadioCards
            legend="Planning mode"
            description="Choose a final cycle or a repeating continuation."
            errors={errors.mode}
        >
            <RadioCard
                name="mode"
                value="fixed"
                label="Fixed plan"
                description="Use a finite plan with a final cycle."
                checked={values.mode === "fixed"}
                onChange={() => chooseMode("fixed")}
            />
            <RadioCard
                name="mode"
                value="repeating"
                label="Repeating pattern"
                description={
                    editor.context.originalMode === "fixed"
                        ? "Keep existing cycles in place, then follow the repeating pattern."
                        : "Continue the pattern after the saved timeline."
                }
                checked={values.mode === "repeating"}
                onChange={() => chooseMode("repeating")}
            />
        </RadioCards>
    );
    const numbering = (
        <Field
            label="Cycle numbering"
            htmlFor="cycle-numbering"
            errors={errors.number_cycles_by_phase}
        >
            <NativeSelect
                id="cycle-numbering"
                name="number_cycles_by_phase"
                value={values.number_cycles_by_phase || "campaign"}
                onChange={(event) =>
                    change("number_cycles_by_phase", event.target.value)
                }
            >
                <option value="campaign">Across the campaign (1, 2, 3…)</option>
                <option value="phase">
                    Within each phase (1.1, 1.2, 2.1…)
                </option>
            </NativeSelect>
        </Field>
    );
    const plannedDates = values.date_mode !== "manual";
    const dates = "date_start" in editor.values && (
        <Stack as="section" aria-label="Cycle dates">
            <RadioCards
                legend="Cycle dates"
                errors={errors.date_mode}
                description={
                    plannedDates
                        ? "Plan dates for future cycles using a start date and cycle length."
                        : "Set each cycle’s start or end date when you need it."
                }
            >
                <RadioCard
                    name="date_mode"
                    value="manual"
                    label="No planned dates"
                    description="Set dates separately on each cycle."
                    checked={!plannedDates}
                    onChange={() => change("date_mode", "manual")}
                />
                <RadioCard
                    name="date_mode"
                    value="planned"
                    label="Plan cycle dates"
                    description="Use a start date and cycle length for future cycles."
                    checked={plannedDates}
                    onChange={() => change("date_mode", "planned")}
                />
            </RadioCards>
            {plannedDates && (
                <Card>
                    <Stack aria-label="Planned date options" as="section">
                        {text(
                            "date_start",
                            editor.kind === "setup" ||
                                (!values.date_mode && editor.context.needsDates)
                                ? byPhase
                                    ? "Cycle 1.1 starts"
                                    : "Cycle 1 starts"
                                : byPhase
                                  ? "Next cycle starts"
                                  : values.date_mode
                                    ? `Cycle ${editor.context.nextCycleNumber ?? 1} starts`
                                    : "First projected cycle starts",
                            { type: "date", required: true },
                        )}
                        <div className="grid grid-cols-2 gap-3">
                            {text("cycle_interval", "Cycle length", {
                                type: "number",
                                min: "1",
                                max: "520",
                                required: true,
                            })}
                            <Field
                                label="Unit"
                                htmlFor="cycle-cycle_unit"
                                errors={errors.cycle_unit}
                            >
                                <NativeSelect
                                    name="cycle_unit"
                                    value={values.cycle_unit}
                                    onChange={(event) =>
                                        change("cycle_unit", event.target.value)
                                    }
                                >
                                    <option value="weeks">Weeks</option>
                                    <option value="months">
                                        Calendar months
                                    </option>
                                </NativeSelect>
                            </Field>
                        </div>
                        <Text variant="supporting">
                            Each range includes its start and end dates.
                        </Text>
                    </Stack>
                </Card>
            )}
        </Stack>
    );
    const navigate = (url: string) =>
        (onNavigate ?? ((href) => window.location.assign(href)))(url);
    const footer = (
        <FormActions>
            {editor.kind === "setup" && setupStage > 1 && (
                <Button
                    disabled={form.frozen || confirmed || !validPhaseDetails}
                    onClick={() => goToStage(setupStage - 1)}
                >
                    Back
                </Button>
            )}
            {form.conflicted || (unavailable && !form.uncertain) ? (
                <Button
                    variant="primary"
                    onClick={() => {
                        if (planning) clearPlanDraft(editor);
                        if (form.conflicted) form.review(reviewUrl);
                        else navigate(editor.back);
                    }}
                >
                    Review current schedule
                </Button>
            ) : (
                <Button
                    type="submit"
                    busy={form.pending || (confirmed && navigation?.pending)}
                    variant={
                        editor.kind === "setup" && setupStage < 3
                            ? "primary"
                            : deletion
                              ? "danger"
                              : "success"
                    }
                    disabled={
                        form.pending ||
                        confirmed ||
                        navigation?.pending ||
                        !!invalidRewardPhase
                    }
                >
                    {form.uncertain
                        ? "Retry save"
                        : editor.kind === "setup"
                          ? setupStage === 1
                              ? "Customise schedule"
                              : setupStage === 2
                                ? "Review schedule"
                                : "Set up phases & cycles"
                          : editor.kind === "plan-cycles"
                            ? "Add cycles"
                            : [
                                    "advance",
                                    "start",
                                    "finish",
                                    "delete-phase",
                                    "delete-cycle",
                                ].includes(editor.kind)
                              ? editor.heading
                              : "Save"}
                </Button>
            )}
            <Button
                variant="ghost"
                disabled={
                    form.pending ||
                    form.uncertain ||
                    confirmed ||
                    navigation?.pending
                }
                onClick={() => {
                    if (planning) clearPlanDraft(editor);
                    if (form.conflicted) form.review(editor.back);
                    else navigate(editor.back);
                }}
            >
                Cancel
            </Button>
        </FormActions>
    );
    return (
        <EditorFrame
            page={isPageEditor(editor)}
            back={editor.back}
            footer={footer}
            title={editor.heading}
            breadcrumb={breadcrumb}
            busy={form.pending || navigation?.pending}
            lead={
                editor.kind === "setup"
                    ? setupStage === 1
                        ? "Choose a starting point. You can change its phases, cycle counts and dates before setting up your campaign."
                        : setupStage === 2
                          ? "Choose phases, cycle dates and the current cycle."
                          : "Review phases, cycle counts and dates before setting up this campaign."
                    : editor.lead
            }
            formProps={{ method: "post", action: editor.action }}
            pending={
                form.pending ||
                form.uncertain ||
                confirmed ||
                navigation?.pending
            }
            onSubmit={(event) => {
                if ((unavailable && !form.uncertain) || invalidRewardPhase)
                    event.preventDefault();
                else if (editor.kind === "setup" && setupStage < 3) {
                    event.preventDefault();
                    goToStage(setupStage + 1);
                } else void form.save(event);
            }}
            onDismiss={() => {
                if (
                    !form.pending &&
                    !form.uncertain &&
                    !confirmed &&
                    !navigation?.pending
                )
                    form.conflicted
                        ? form.review(editor.back)
                        : navigate(editor.back);
            }}
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={editor.csrfToken}
            />
            {Object.entries(values)
                .filter(([name]) => !fields.has(name))
                .map(([name, value]) => (
                    <input key={name} type="hidden" name={name} value={value} />
                ))}
            {editor.context.selectStart === true && !unavailable ? (
                <Field
                    label="Cycle to start"
                    htmlFor="cycle-start_target"
                    errors={errors.start_target}
                >
                    <NativeSelect
                        name="start_target"
                        value={values.start_target ?? ""}
                        required
                        disabled={form.frozen || confirmed}
                        onChange={(event) =>
                            change("start_target", event.target.value)
                        }
                    >
                        <option value="">Choose a cycle</option>
                        {(
                            editor.context.startChoices as Array<{
                                value: string;
                                label: string;
                            }>
                        ).map((choice) => (
                            <option key={choice.value} value={choice.value}>
                                {choice.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            ) : (
                editor.kind === "start" && (
                    <input
                        type="hidden"
                        name="start_target"
                        value={values.start_target ?? ""}
                    />
                )
            )}
            {deletion && !unavailable && (
                <Stack>
                    <p>
                        {Number(editor.context.savedCount)}{" "}
                        {editor.kind === "delete-phase" ? "saved " : ""}
                        {Number(editor.context.savedCount) === 1
                            ? "cycle will"
                            : "cycles will"}{" "}
                        be removed from the schedule.
                        {editor.kind === "delete-phase" &&
                            editor.context.occurrenceOnly !== true &&
                            (editor.context.repeating
                                ? " This phase will also be removed from every repetition of the future pattern."
                                : ` ${Number(editor.context.futureCount)} projected cycles will also be removed.`)}
                    </p>
                    {Number(editor.context.projectedPrefix) > 0 && (
                        <p>
                            Earlier projected cycles will be saved to keep their
                            original numbers. The future pattern will remain
                            unchanged.
                        </p>
                    )}
                    <p>
                        {Number(editor.context.battleCount) > 0 && (
                            <>
                                {Number(editor.context.battleCount)}{" "}
                                {Number(editor.context.battleCount) === 1
                                    ? "battle will"
                                    : "battles will"}{" "}
                                have no phase.{" "}
                            </>
                        )}
                        Battles and results will be kept. Recorded actions and
                        cycle history will be kept.
                    </p>
                    {editor.context.replacesCurrent === true ? (
                        <Field
                            label="Current cycle after deletion"
                            htmlFor="cycle-current_choice"
                            errors={errors.current_choice}
                        >
                            <NativeSelect
                                name="current_choice"
                                value={values.current_choice ?? ""}
                                required
                                disabled={form.frozen || confirmed}
                                onChange={(event) =>
                                    change("current_choice", event.target.value)
                                }
                            >
                                <option value="">Choose a current cycle</option>
                                <option value="none">No current cycle</option>
                                {currentChoices.map((choice) => (
                                    <option
                                        key={choice.value}
                                        value={choice.value}
                                    >
                                        {choice.label}
                                    </option>
                                ))}
                            </NativeSelect>
                        </Field>
                    ) : (
                        <input
                            type="hidden"
                            name="current_choice"
                            value={values.current_choice ?? ""}
                        />
                    )}
                    <Text variant="supporting">
                        Deleting does not start a cycle, give rewards or send
                        notifications.
                    </Text>
                </Stack>
            )}
            {form.hasErrors && (
                <Alert
                    tone="error"
                    dismissible={false}
                    ref={form.summary}
                    tabIndex={-1}
                    aria-label="Schedule save errors"
                >
                    <FieldErrors
                        errors={[
                            ...Object.values(errors).flat(),
                            ...(form.notice ? [form.notice] : []),
                        ]}
                    />
                </Alert>
            )}
            {form.conflicted && current && (
                <Alert tone="warning" dismissible={false}>
                    <Text variant="emphasis">Current schedule</Text>
                    <p>
                        {current.cycle}
                        {current.phase ? ` · ${current.phase}` : ""}
                    </p>
                    <p className="mt-2">
                        Your draft remains below. Review the current schedule
                        before making another change.
                    </p>
                </Alert>
            )}
            {navigation?.error && (
                <Alert tone="error" dismissible={false}>
                    <p>
                        {confirmed && "Saved. "}
                        {navigation.error}
                    </p>
                    <Button
                        size="sm"
                        disabled={!confirmed && form.frozen}
                        onClick={navigation.retry}
                    >
                        Try again
                    </Button>
                </Alert>
            )}
            <div
                className={
                    isPageEditor(editor)
                        ? "px-1"
                        : "max-h-[60vh] overflow-y-auto px-1"
                }
            >
                <Stack
                    disabled={controlsDisabled}
                    spacing="roomy"
                    as="fieldset"
                >
                    {editor.kind === "setup" && (
                        <Stack spacing="roomy" as="section">
                            <FlowProgress
                                steps={[
                                    "Starting schedule",
                                    "Customise schedule",
                                    "Review schedule",
                                ].map((label, index) => ({
                                    label,
                                    current: index + 1 === setupStage,
                                    complete: index + 1 < setupStage,
                                    href:
                                        !form.frozen &&
                                        validPhaseDetails &&
                                        index + 1 < setupStage
                                            ? stageHref(index + 1)
                                            : "",
                                }))}
                            />
                            <SectionHeading
                                level={2}
                                id="cycle-setup-step"
                                tabIndex={-1}
                                variant={setupStage === 1 ? "step" : "hidden"}
                            >
                                {setupStage === 1
                                    ? "Choose a starting schedule"
                                    : setupStage === 2
                                      ? "Customise schedule"
                                      : "Review schedule"}
                            </SectionHeading>
                            {setupStage === 1 && (
                                <Field
                                    label="Starting schedule"
                                    htmlFor="cycle-template"
                                    errors={errors.template_id}
                                    description="Start with a custom schedule or use a template. You can edit every phase before saving."
                                >
                                    <NativeSelect
                                        name="template_id"
                                        value={values.template_id}
                                        onChange={(event) => {
                                            const template =
                                                editor.templates.find(
                                                    (item) =>
                                                        item.id ===
                                                        event.target.value,
                                                );
                                            form.setValues({
                                                ...values,
                                                template_id: event.target.value,
                                                setup_definition:
                                                    template?.definition
                                                        ? JSON.stringify(
                                                              template.definition,
                                                          )
                                                        : JSON.stringify(
                                                              editor.context
                                                                  .customDefinition,
                                                          ),
                                            });
                                        }}
                                    >
                                        <option value="">Custom</option>
                                        {editor.templates.map((template) => (
                                            <option
                                                key={template.id}
                                                value={template.id}
                                            >
                                                {template.name}
                                            </option>
                                        ))}
                                    </NativeSelect>
                                </Field>
                            )}
                            {invalidRewardPhase && (
                                <Alert tone="error" dismissible={false}>
                                    Edit the reward amounts in{" "}
                                    {invalidRewardPhase.details.name} before
                                    continuing.
                                </Alert>
                            )}
                            <SetupDraft
                                onDetailsValidityChange={setValidPhaseDetails}
                                draft={definition}
                                review={setupStage !== 2}
                                disabled={controlsDisabled}
                                cyclesOptions={
                                    <>
                                        {mode}
                                        {numbering}
                                    </>
                                }
                                mode={values.mode}
                                onChange={(value) =>
                                    change("setup_definition", value)
                                }
                            />
                            {setupStage === 2 && (
                                <>
                                    <Stack
                                        spacing="compact"
                                        as="fieldset"
                                        aria-describedby="starting-cycle-help"
                                    >
                                        <legend className="sr-only">
                                            Starting cycle
                                        </legend>
                                        <Toggle
                                            label="Start with cycle active"
                                            checked={!noCurrent}
                                            onCheckedChange={(checked) =>
                                                change(
                                                    "no_current",
                                                    checked ? "" : "on",
                                                )
                                            }
                                        />
                                        <FieldDescription id="starting-cycle-help">
                                            Make the selected cycle current when
                                            you save. Leave this off to activate
                                            a cycle later.
                                        </FieldDescription>
                                        {!noCurrent &&
                                            text(
                                                "current_number",
                                                byPhase
                                                    ? "Cycle position in the campaign"
                                                    : "Current cycle number",
                                                {
                                                    type: "number",
                                                    help: byPhase
                                                        ? `Position ${currentNumber} starts Cycle ${currentSetupNumber()}.`
                                                        : "Starts at Cycle 1 if left blank.",
                                                    min: "1",
                                                    max: "1000",
                                                },
                                            )}
                                    </Stack>
                                    {dates}
                                </>
                            )}
                            {setupStage === 3 && (
                                <>
                                    <Table
                                        hover={false}
                                        className="border border-box-border [&_tbody_th]:font-semibold [&_tbody_th]:text-ink-900 dark:[&_tbody_th]:text-ink-100 [&_tbody_th]:whitespace-normal"
                                    >
                                        <Text
                                            as="caption"
                                            variant="strong"
                                            className="pb-2 text-left"
                                        >
                                            Schedule settings
                                        </Text>
                                        <tbody>
                                            <tr>
                                                <th
                                                    scope="row"
                                                    className="w-1/2"
                                                >
                                                    Campaign length
                                                </th>
                                                <td className="text-right">
                                                    {values.mode === "repeating"
                                                        ? "Repeating"
                                                        : "Fixed"}
                                                </td>
                                            </tr>
                                            <tr>
                                                <th
                                                    scope="row"
                                                    className="w-1/2"
                                                >
                                                    Cycle numbering
                                                </th>
                                                <td className="text-right">
                                                    {values.number_cycles_by_phase ===
                                                    "phase"
                                                        ? "Within each phase"
                                                        : "Across the campaign"}
                                                </td>
                                            </tr>
                                            <tr>
                                                <th
                                                    scope="row"
                                                    className="w-1/2"
                                                >
                                                    Cycle dates
                                                </th>
                                                <td className="text-right">
                                                    {plannedDates
                                                        ? "Planned dates"
                                                        : "No planned dates"}
                                                </td>
                                            </tr>
                                            {plannedDates && (
                                                <>
                                                    <tr>
                                                        <th
                                                            scope="row"
                                                            className="w-1/2"
                                                        >
                                                            {byPhase
                                                                ? "Cycle 1.1 starts"
                                                                : "Cycle 1 starts"}
                                                        </th>
                                                        <td className="text-right">
                                                            <time
                                                                dateTime={
                                                                    values.date_start
                                                                }
                                                            >
                                                                {values.date_start
                                                                    ? new Date(
                                                                          `${values.date_start}T00:00:00Z`,
                                                                      ).toLocaleDateString(
                                                                          "en-GB",
                                                                          {
                                                                              day: "numeric",
                                                                              month: "short",
                                                                              year: "numeric",
                                                                              timeZone:
                                                                                  "UTC",
                                                                          },
                                                                      )
                                                                    : "Not set"}
                                                            </time>
                                                        </td>
                                                    </tr>
                                                    <tr>
                                                        <th
                                                            scope="row"
                                                            className="w-1/2"
                                                        >
                                                            Cycle length
                                                        </th>
                                                        <td className="text-right">
                                                            {
                                                                values.cycle_interval
                                                            }{" "}
                                                            {Number(
                                                                values.cycle_interval,
                                                            ) === 1
                                                                ? values.cycle_unit.slice(
                                                                      0,
                                                                      -1,
                                                                  )
                                                                : values.cycle_unit}
                                                        </td>
                                                    </tr>
                                                </>
                                            )}
                                            <tr>
                                                <th
                                                    scope="row"
                                                    className="w-1/2"
                                                >
                                                    Current cycle
                                                </th>
                                                <td className="text-right">
                                                    {noCurrent
                                                        ? "None"
                                                        : `Cycle ${currentSetupNumber()}`}
                                                </td>
                                            </tr>
                                        </tbody>
                                    </Table>
                                    <Text variant="body">
                                        You can edit phases and cycles on the
                                        timeline after setup.
                                    </Text>
                                </>
                            )}
                            {setupStage === 3 &&
                                editor.context.activates === true &&
                                !noCurrent && (
                                    <Alert tone="warning" dismissible={false}>
                                        Selecting “Set up phases &amp; cycles”
                                        starts Cycle {currentSetupNumber()}.
                                        This will send notifications to players
                                        participating in the campaign.
                                    </Alert>
                                )}
                        </Stack>
                    )}
                    {fields.has("name") &&
                        text("name", "Phase name", { required: true })}
                    <TimelineEditor
                        editor={editor}
                        values={values}
                        errors={errors}
                        onChange={form.setValues}
                    />
                    {["cycle", "add-cycle"].includes(editor.kind) && (
                        <>
                            {!datesOnly && (
                                <>
                                    {editor.kind === "cycle" && (
                                        <Field
                                            label="Phase"
                                            htmlFor="cycle-phase"
                                            errors={errors.phase_id}
                                        >
                                            <NativeSelect
                                                name="phase_id"
                                                value={values.phase_id}
                                                onChange={(event) =>
                                                    change(
                                                        "phase_id",
                                                        event.target.value,
                                                    )
                                                }
                                            >
                                                {definitionPhases.map(
                                                    (phase) => (
                                                        <option
                                                            key={phase.id}
                                                            value={
                                                                phase.phaseId ??
                                                                phase.id
                                                            }
                                                        >
                                                            {phase.name}
                                                        </option>
                                                    ),
                                                )}
                                            </NativeSelect>
                                        </Field>
                                    )}
                                    {text("custom_name", "Custom cycle name", {
                                        help: "Leave blank to use its cycle number.",
                                    })}
                                </>
                            )}
                            <Stack spacing="tight">
                                <div className="grid gap-3 sm:grid-cols-2">
                                    {text("starts_on", "Start date", {
                                        type: "date",
                                        describedBy: "cycle-dates-help",
                                    })}
                                    {text("ends_on", "End date", {
                                        type: "date",
                                        describedBy: "cycle-dates-help",
                                    })}
                                </div>
                                <FieldDescription id="cycle-dates-help">
                                    Start and end dates are optional. You can
                                    set either one.
                                </FieldDescription>
                            </Stack>
                        </>
                    )}
                    {editor.kind === "cycle" &&
                        shiftContext &&
                        values.ends_on &&
                        Number.isFinite(shiftDays) &&
                        (shiftContext.endsOn
                            ? shiftDays !== 0 || shiftLater
                            : shiftDays > 0) && (
                            <Stack
                                spacing="tight"
                                as="section"
                                aria-label="Later cycle dates"
                            >
                                <Toggle
                                    label="Move later cycle dates too"
                                    checked={shiftLater}
                                    onCheckedChange={(checked) =>
                                        change(
                                            "shift_later",
                                            checked ? "on" : "",
                                        )
                                    }
                                />
                                <Text variant="caption">
                                    {Number.isFinite(shiftDays) &&
                                    shiftDays !== 0
                                        ? `${Math.abs(shiftDays)} ${Math.abs(shiftDays) === 1 ? "day" : "days"} ${shiftDays < 0 ? "earlier" : "later"}. `
                                        : ""}
                                    Moves each known later date by the same
                                    amount. Dates that are not set stay unset.
                                </Text>
                            </Stack>
                        )}
                    {fields.has("description") && (
                        <Field
                            label="Description and rules"
                            htmlFor="cycle-description"
                            errors={errors.description}
                        >
                            <Textarea
                                name="description"
                                rows={4}
                                value={values.description}
                                onChange={(event) =>
                                    change("description", event.target.value)
                                }
                            />
                        </Field>
                    )}
                    {fields.has("effects") && (
                        <Field
                            label="Notes"
                            htmlFor="cycle-effects"
                            errors={errors.effects}
                        >
                            <Textarea
                                name="effects"
                                rows={3}
                                value={values.effects}
                                onChange={(event) =>
                                    change("effects", event.target.value)
                                }
                            />
                        </Field>
                    )}
                    {["phase", "add-phase"].includes(editor.kind) && (
                        <RewardSettings
                            value={values.rewards}
                            onChange={(value) => change("rewards", value)}
                        />
                    )}
                    {editor.kind === "plan" && (
                        <>
                            {mode}
                            {values.mode === "fixed" &&
                            editor.context.originalMode === "repeating" &&
                            typeof editor.context.fixedEndpoint === "number" ? (
                                <Alert tone="info" dismissible={false}>
                                    {byPhase
                                        ? `This plan has ${editor.context.fixedEndpoint} cycles.`
                                        : `This plan ends at Cycle ${editor.context.fixedEndpoint}.`}{" "}
                                    The remaining cycles complete the current
                                    repeat. You can edit or remove unused future
                                    cycles on the timeline.
                                </Alert>
                            ) : (
                                <Card>
                                    <Text
                                        variant="supporting"
                                        className="flex items-start gap-2"
                                    >
                                        <Icon
                                            name="circle-question-mark"
                                            className="mt-0.5 size-4 shrink-0"
                                        />
                                        {values.mode === "fixed"
                                            ? "Edit or remove unused future cycles on the timeline."
                                            : "Existing cycles stay in place. The repeating pattern follows the saved timeline."}
                                    </Text>
                                </Card>
                            )}
                            {numbering}
                            {dates}
                        </>
                    )}
                    {editor.kind === "pattern" && (
                        <Stack
                            as="section"
                            aria-labelledby="pattern-steps-heading"
                        >
                            <SectionHeading
                                level={2}
                                id="pattern-steps-heading"
                            >
                                Pattern steps
                            </SectionHeading>
                            <Text variant="supporting">
                                These steps describe the generated continuation
                                after the saved timeline.
                            </Text>
                            <input
                                type="hidden"
                                name="steps"
                                value={values.steps ?? "[]"}
                            />
                            <FieldErrors errors={errors.steps ?? []} />
                            <Card>
                                <PlanSteps
                                    value={values.steps ?? "[]"}
                                    phases={definitionPhases}
                                    disabled={controlsDisabled}
                                    onChange={(value) => change("steps", value)}
                                />
                            </Card>
                        </Stack>
                    )}
                </Stack>
            </div>
        </EditorFrame>
    );
}
