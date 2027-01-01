import {
    Fragment,
    useState,
    useLayoutEffect,
    useId,
    useRef,
    type ReactNode,
    type Ref,
    type ComponentProps,
    type FormEvent,
    type MouseEvent,
} from "react";
import { fieldErrors } from "../../http/command";
import {
    SectionHeading,
    Text,
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    ChoiceInput,
    FieldErrorSummary,
    FieldErrors,
    GangFigures,
    ModelCard,
    type ModelScreenTab,
    QuickSwitcher,
    UserLink,
    ModelHeader,
    useWorkflowForm,
    WorkflowPage,
    FormActions,
    type ModelCardData,
} from "../../ui";

type Group = {
    key: string;
    choose: string;
    visible: boolean;
    options: { key: string; name: string; price: number; checked: boolean }[];
};
type Current = { name: string; options: string[] };
export type ModelOptionsProps = {
    navigationKey: string;
    modelKey?: string;
    onNavigate?: (url: string) => void;
    name: string;
    role: string;
    owner: ComponentProps<typeof UserLink>;
    gangName: string;
    gangHref: string;
    figures: ComponentProps<typeof GangFigures>["data"] | null;
    card: ModelCardData | null;
    tabs: ModelScreenTab[];
    switcher: ComponentProps<typeof QuickSwitcher> | null;
    groups: Group[];
    values: {
        gang: string;
        selection: string;
        snapshot: string;
        request_key: string;
        selection_label: string;
    };
    errors: Record<string, string[]>;
    conflict: Current | null;
    action: string;
    recoveryHref?: string;
    recoveryOnly?: boolean;
    equipmentFixed?: boolean;
    removed?: boolean;
    back: string;
    commandHref: string;
    signInHref: string;
    csrfToken: string;
    recoveryKey: string;
    messages: {
        text: string;
        tone: "success" | "error" | "warning" | "info";
    }[];
};
function currentOptions(value: unknown): value is Current {
    if (!value || typeof value !== "object") return false;
    const data = value as Current;
    return (
        typeof data.name === "string" &&
        Array.isArray(data.options) &&
        data.options.every((name) => typeof name === "string")
    );
}
export function selectedKeys(raw: string): string[] {
    try {
        const value: unknown = JSON.parse(raw);
        return Array.isArray(value) &&
            value.every((key) => typeof key === "string")
            ? value
            : [];
    } catch {
        return [];
    }
}
function ChoiceGroup({
    group,
    first,
    selected,
    toggle,
    invalid,
    problemKey,
    feedback,
    issuesId,
}: {
    group: Group;
    first: boolean;
    selected: string[];
    toggle: (group: Group, key: string, checked: boolean) => void;
    invalid: boolean;
    problemKey?: string;
    feedback: ReactNode;
    issuesId: string;
}) {
    const options =
        group.choose === "one-or-none"
            ? [
                  ...group.options,
                  {
                      key: "",
                      name: "None",
                      price: 0,
                      checked: !group.options.some((o) => o.checked),
                  },
              ]
            : group.options;
    return (
        <div className={first ? "" : "mt-2 border-t border-box-border pt-3"}>
            <fieldset>
                <Text
                    as="legend"
                    variant="eyebrow"
                    className={first ? "mb-1 py-1" : "py-1"}
                >
                    {group.choose === "one"
                        ? "Choose one"
                        : group.choose === "any"
                          ? "Choose any"
                          : "Choose one, or none"}
                </Text>
                <div className="flex flex-col gap-1">
                    {options.map((option) => {
                        const checked = option.key
                            ? selected.includes(option.key)
                            : !group.options.some((o) =>
                                  selected.includes(o.key),
                              );
                        const problem = invalid && option.checked !== checked;
                        return (
                            <Fragment key={option.key}>
                                <label className="flex min-h-9 cursor-pointer items-center gap-2 rounded-control py-0.5 hover:bg-ink-500/5">
                                    <ChoiceInput
                                        type={
                                            group.choose === "any"
                                                ? "checkbox"
                                                : "radio"
                                        }
                                        name={`option-${group.key}`}
                                        value={option.key}
                                        checked={checked}
                                        aria-invalid={problem || undefined}
                                        aria-describedby={
                                            problem ? issuesId : undefined
                                        }
                                        onChange={(event) =>
                                            toggle(
                                                group,
                                                option.key,
                                                event.target.checked,
                                            )
                                        }
                                    />
                                    <Text
                                        as="span"
                                        variant={
                                            option.key
                                                ? "small-strong"
                                                : "small"
                                        }
                                        className="min-w-0"
                                    >
                                        {option.name}
                                    </Text>
                                    {!!option.price && (
                                        <Text
                                            as="span"
                                            variant="caption"
                                            className="shrink-0"
                                        >
                                            {option.price > 0 ? "+" : ""}
                                            {option.price}¢
                                        </Text>
                                    )}
                                </label>
                                {problemKey === option.key && feedback}
                            </Fragment>
                        );
                    })}
                </div>
            </fieldset>
        </div>
    );
}

export function ModelOptions(
    props: ModelOptionsProps & {
        onReload?: () => void;
        live?: {
            reading?: "saved" | "review" | "switch" | "card";
            onCardLink: (event: MouseEvent) => void;
            cardControls: Pick<
                ComponentProps<typeof ModelCard>,
                | "onTally"
                | "pendingTally"
                | "pendingChoice"
                | "onChoiceVisibility"
            >;
            busy: boolean;
            error: ReactNode;
            message: string;
            heading: Ref<HTMLHeadingElement>;
            focusSave: Ref<HTMLButtonElement>;
            open: (href: string) => void;
            onSaved: (
                message: string,
                submitted: ModelOptionsProps["values"],
            ) => void;
            review: () => void;
            editing: (
                locked: boolean,
                draft: ModelOptionsProps["values"] | null,
            ) => void;
        };
    },
) {
    const [current, setCurrent] = useState(props.conflict);
    const [removed, setRemoved] = useState(!!props.removed);
    const { live } = props;
    const submitted = useRef(props.values);
    const confirmation = useRef("");
    const issuesId = useId();
    const workflow = useWorkflowForm({
        ...props,
        commandHref: live ? props.commandHref + "?inline=1" : props.commandHref,
        onComplete: () =>
            live?.onSaved(confirmation.current, submitted.current),
        initialConflict: !!props.conflict || !!props.removed,
        optionalRecoveryFields: ["selection_label"],
        interpret(status, data) {
            if (status === 200 && typeof data.nextUrl === "string") {
                if (!live) return { kind: "saved", nextUrl: data.nextUrl };
                if (
                    data.modelKey !== props.modelKey ||
                    data.gang !== props.values.gang ||
                    data.requestKey !== submitted.current.request_key ||
                    typeof data.message !== "string" ||
                    !data.message ||
                    typeof data.replayed !== "boolean"
                )
                    return null;
                if (data.nextUrl === props.gangHref)
                    return { kind: "saved", nextUrl: props.gangHref };
                if (data.nextUrl !== props.action.split("?")[0]) return null;
                confirmation.current = data.message;
                return { kind: "completed" };
            }
            if (
                status === 409 &&
                data.code === "model_removed" &&
                fieldErrors(data.errors)
            ) {
                setRemoved(true);
                return { kind: "conflict", errors: data.errors };
            }
            if (
                status === 409 &&
                data.code === "revision_conflict" &&
                currentOptions(data.current) &&
                fieldErrors(data.errors)
            ) {
                setCurrent(data.current);
                return { kind: "conflict", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const selected = selectedKeys(workflow.values.selection);
    const groups = props.groups.filter((group) => group.visible);
    const changed = groups
        .flatMap((group) => group.options)
        .filter((option) => selected.includes(option.key) !== option.checked);
    const dirty = changed.length > 0;
    const issues = Object.values(workflow.errors).flat();
    const invalid = issues.length > 0 && !workflow.frozen;
    // Django validates the combination. Point to the first addition (or
    // removal), and associate the reason with every changed choice.
    const problemKey = invalid
        ? (changed.find((option) => !option.checked) ?? changed[0])?.key
        : undefined;
    const feedback = workflow.hasErrors ? (
        <FieldErrorSummary
            ref={workflow.summary}
            id={issuesId}
            aria-label="Save errors"
            className="scroll-mt-24"
            onFocus={(event) =>
                event.currentTarget.scrollIntoView?.({ block: "center" })
            }
            messages={[issues, workflow.notice]}
        />
    ) : null;
    const frozen = workflow.frozen || !!live?.reading;
    const saving = workflow.pending || (live?.reading === "saved" && live.busy);
    useLayoutEffect(() => {
        live?.editing(workflow.frozen, dirty ? workflow.values : null);
    }, [live, workflow.frozen, workflow.values, dirty]);
    function save(event: FormEvent<HTMLFormElement>) {
        if (live?.reading) {
            event.preventDefault();
            return;
        }
        submitted.current = workflow.values;
        if (props.recoveryHref)
            window.history.replaceState(
                window.history.state,
                "",
                props.recoveryHref,
            );
        workflow.clearFeedback();
        return workflow.save(event);
    }
    if (props.recoveryOnly) {
        return (
            <WorkflowPage
                title="Recover options"
                lead={props.name}
                breadcrumb={
                    <Breadcrumbs
                        items={[
                            { label: <UserLink {...props.owner} /> },
                            { label: props.gangName, href: props.gangHref },
                            { label: "Recover options" },
                        ]}
                    />
                }
                method="post"
                action={props.action}
                onSubmit={save}
                aria-busy={workflow.pending}
                footer={
                    <FormActions>
                        {workflow.conflicted ? (
                            <Button
                                type="button"
                                variant="primary"
                                onClick={() => workflow.review(props.gangHref)}
                            >
                                Return to gang
                            </Button>
                        ) : workflow.uncertain ? (
                            <Button
                                type="submit"
                                variant="success"
                                busy={workflow.pending}
                                disabled={workflow.pending}
                            >
                                Retry save
                            </Button>
                        ) : (
                            <ButtonLink href={props.gangHref} variant="ghost">
                                Return to gang
                            </ButtonLink>
                        )}
                    </FormActions>
                }
            >
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={props.csrfToken}
                />
                {Object.entries(workflow.values).map(([name, value]) => (
                    <input key={name} type="hidden" name={name} value={value} />
                ))}
                {props.messages.map((message, index) => (
                    <Alert key={index} tone={message.tone}>
                        {message.text}
                    </Alert>
                ))}
                <p>
                    {props.equipmentFixed
                        ? "This model’s equipment is fixed."
                        : "This model was removed from the gang."}
                </p>
                {workflow.uncertain ? (
                    <p>
                        Submitted options:{" "}
                        {workflow.values.selection_label || "Original options"}.
                    </p>
                ) : !workflow.conflicted ? (
                    <p>No unconfirmed save was found in this browser.</p>
                ) : null}
                {workflow.hasErrors && (
                    <FieldErrorSummary
                        ref={workflow.summary}
                        aria-label="Save errors"
                    >
                        <FieldErrors
                            errors={[
                                ...Object.values(workflow.errors).flat(),
                                ...(workflow.notice ? [workflow.notice] : []),
                            ]}
                        />
                    </FieldErrorSummary>
                )}
                {workflow.notice && (
                    <ButtonLink
                        href={props.signInHref}
                        variant="ghost"
                        onClick={(event) => {
                            event.preventDefault();
                            workflow.recoverAt(
                                props.signInHref,
                                event.currentTarget.closest("form")!,
                            );
                        }}
                    >
                        Sign in
                    </ButtonLink>
                )}
            </WorkflowPage>
        );
    }
    function toggle(group: Group, key: string, checked: boolean) {
        workflow.clearFeedback();
        const exclusive = group.choose !== "any";
        const existing = exclusive
            ? selected.filter(
                  (value) =>
                      !group.options.some((option) => option.key === value),
              )
            : selected.filter((value) => value !== key);
        const next = checked && key ? [...existing, key] : existing;
        workflow.setValues({
            ...workflow.values,
            selection: JSON.stringify(next),
            selection_label: props.groups
                .flatMap((group) => group.options)
                .filter((option) => next.includes(option.key))
                .map((option) => option.name)
                .join(", "),
        });
    }
    return (
        <ModelHeader
            headingRef={live?.heading}
            title={props.name}
            tabs={props.tabs}
            lead={props.role || undefined}
            trailing={
                props.switcher ? (
                    <QuickSwitcher
                        {...props.switcher}
                        onFollow={live?.open}
                        busy={live?.busy && live.reading === "switch"}
                        disabled={frozen}
                    />
                ) : undefined
            }
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: <UserLink {...props.owner} /> },
                        { label: props.gangName, href: props.gangHref },
                        { label: props.name },
                    ]}
                />
            }
            actions={
                props.figures ? <GangFigures data={props.figures} /> : undefined
            }
        >
            {props.messages.map((message, index) => (
                <Alert key={index} tone={message.tone}>
                    {message.text}
                </Alert>
            ))}
            <div className="n26-model-overview">
                <Card
                    className="min-w-0"
                    header={
                        <SectionHeading level={2} variant="strong">
                            Options
                        </SectionHeading>
                    }
                >
                    {groups.length ||
                    workflow.hasErrors ||
                    workflow.uncertain ||
                    workflow.conflicted ? (
                        <form
                            method="post"
                            action={props.action}
                            onSubmit={save}
                            aria-busy={saving}
                        >
                            <input
                                type="hidden"
                                name="csrfmiddlewaretoken"
                                value={props.csrfToken}
                            />
                            {Object.entries(workflow.values).map(
                                ([name, value]) => (
                                    <input
                                        key={name}
                                        type="hidden"
                                        name={name}
                                        value={value}
                                    />
                                ),
                            )}
                            {!problemKey && feedback}
                            {workflow.uncertain &&
                                workflow.values.selection_label && (
                                    <Text variant="supporting" className="mb-3">
                                        Submitted options:{" "}
                                        {workflow.values.selection_label}.
                                    </Text>
                                )}
                            {workflow.conflicted && current && (
                                <Text
                                    as="div"
                                    variant="small"
                                    className="mb-4"
                                    role="region"
                                    aria-label="Current model options"
                                >
                                    <p>
                                        Current options for {current.name}:{" "}
                                        {current.options.join(", ") || "None"}.
                                    </p>
                                </Text>
                            )}
                            <fieldset
                                disabled={frozen}
                                aria-invalid={invalid || undefined}
                                aria-describedby={
                                    invalid ? issuesId : undefined
                                }
                                className="contents"
                            >
                                {groups.map((group, index) => (
                                    <ChoiceGroup
                                        key={group.key}
                                        group={group}
                                        first={index === 0}
                                        selected={selected}
                                        toggle={toggle}
                                        invalid={invalid}
                                        problemKey={problemKey}
                                        feedback={feedback}
                                        issuesId={issuesId}
                                    />
                                ))}
                            </fieldset>
                            {live?.error}
                            <FormActions
                                className="mt-3 border-t border-box-border pt-3"
                                issueCount={invalid ? issues.length : 0}
                            >
                                {live &&
                                    !workflow.hasErrors &&
                                    !live.error &&
                                    (dirty || live.message) && (
                                        <Text
                                            variant="supporting"
                                            className="mr-auto flex min-h-10 min-w-24 flex-1 items-center"
                                        >
                                            {dirty
                                                ? "Unsaved choices"
                                                : live.message}
                                        </Text>
                                    )}
                                {workflow.notice && (
                                    <ButtonLink
                                        href={props.signInHref}
                                        variant="ghost"
                                        size="sm"
                                        onClick={(event) => {
                                            event.preventDefault();
                                            workflow.recoverAt(
                                                props.signInHref,
                                                event.currentTarget.closest(
                                                    "form",
                                                )!,
                                            );
                                        }}
                                    >
                                        Sign in
                                    </ButtonLink>
                                )}
                                {workflow.notice && (
                                    <ButtonLink
                                        href={
                                            props.recoveryHref ?? props.action
                                        }
                                        variant="ghost"
                                        size="sm"
                                        onClick={(event) => {
                                            event.preventDefault();
                                            workflow.recoverAt(
                                                props.recoveryHref ??
                                                    props.action,
                                                event.currentTarget.closest(
                                                    "form",
                                                )!,
                                            );
                                        }}
                                    >
                                        Reload form
                                    </ButtonLink>
                                )}
                                {workflow.conflicted ? (
                                    <Button
                                        type="button"
                                        variant="primary"
                                        busy={
                                            live?.reading === "review" &&
                                            !live.error
                                        }
                                        disabled={!!live?.reading}
                                        onClick={() =>
                                            workflow.review(
                                                removed
                                                    ? props.gangHref
                                                    : (live?.review ??
                                                          props.action),
                                            )
                                        }
                                    >
                                        {removed
                                            ? "Return to gang"
                                            : "Review current options"}
                                    </Button>
                                ) : (
                                    <Button
                                        type="submit"
                                        variant="success"
                                        size="sm"
                                        ref={live?.focusSave}
                                        busy={saving}
                                        disabled={
                                            workflow.pending || !!live?.reading
                                        }
                                    >
                                        {workflow.uncertain
                                            ? "Retry save"
                                            : "Save options"}
                                    </Button>
                                )}
                            </FormActions>
                        </form>
                    ) : (
                        <>
                            {live?.error}
                            <Text variant="muted">
                                {props.name}'s profile offers no options to
                                choose.
                            </Text>
                        </>
                    )}
                </Card>
                {/* On wide screens the fighter stays in the same column as Edit and Equip. */}
                {props.card && (
                    <div
                        className="min-w-0 lg:order-first"
                        onClick={live?.onCardLink}
                    >
                        <ModelCard
                            card={props.card}
                            csrfToken={props.csrfToken}
                            frozen={frozen}
                            {...live?.cardControls}
                            countersFrozen={
                                frozen && !live?.cardControls.pendingTally
                            }
                        />
                    </div>
                )}
            </div>
        </ModelHeader>
    );
}
