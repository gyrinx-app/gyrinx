import {
    Fragment,
    type ComponentProps,
    type FormEvent,
    type MouseEvent,
    useId,
    useEffect,
    useCallback,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import { fieldErrors } from "../http/command";
import {
    holdAnswers,
    keepSiblings,
    prepareArrivalRecovery,
    retainArrivalReturn,
} from "./arrivalDrafts";
import { isDialogPage, localUrl, readChoice } from "./choicePage";
import type { ChoiceNavigation } from "./ChoiceScreens";
import {
    Alert,
    BusyControlScope,
    Breadcrumbs,
    Button,
    ButtonLink,
    Dialog,
    FieldErrors,
    FormActions,
    FormSection,
    InlineGroup,
    Input,
    Link,
    QuickSwitcher,
    RadioCard,
    RadioCards,
    RollResult,
    SectionHeading,
    Stack,
    Text,
    UserLink,
    WorkflowPage,
    choiceRecipes as recipes,
    showSuccessToast,
    useWorkflowForm,
} from "../ui";

export type ChoiceOption = {
    key: string;
    name: string;
    band: string;
    current: boolean;
    remark: string;
    summary: string;
    rating: number;
    removalRating: number | null;
    control: string;
};
export type ChoiceOffer = {
    label: string;
    takesSeveral: boolean;
    empty: boolean;
    groups: {
        name: string;
        caption: string;
        lifted: boolean;
        options: ChoiceOption[];
    }[];
};
export type ChoiceQuestion = {
    key: string;
    headingId?: string;
    label: string;
    bearer: string;
    chosen: string | null;
    settled: boolean;
    rollHref: string;
    offer: ChoiceOffer;
};
export type ChoiceWorkflowProps = {
    title: string;
    lead: string;
    gangName: string;
    gangHref: string;
    owner: ComponentProps<typeof UserLink>;
    back: string;
    switcher: ComponentProps<typeof QuickSwitcher> | null;
    offer: ChoiceOffer | null;
    rollTable: { dice: string; lowest: number; highest: number } | null;
    roll: {
        key: string;
        total: number;
        dice: string;
        faces: number[];
        landed: string[];
        entered: boolean;
        applied: string;
        threshold: boolean;
        add: { key: string; name: string } | null;
    } | null;
    blocks?: {
        heading: string;
        description: string;
        skippable: boolean;
        questions: ChoiceQuestion[];
    }[];
    mayContinue?: boolean;
    outstanding?: string;
    skipHref?: string;
    values: Record<string, string>;
    errors: Record<string, string[]>;
    action: string;
    commandHref: string;
    csrfToken: string;
    recoveryKey: string;
    arrivalRecoveryKey?: string;
    recoveryHref: string;
    signInHref: string;
    recoveryOnly: boolean;
    terminal: boolean;
    dialog: boolean;
    messages: {
        text: string;
        tone: "success" | "error" | "warning" | "info";
    }[];
};

function Offer({
    offer,
    name,
    value,
    frozen,
    change,
    question = "",
    labelledBy,
    errors = [],
}: {
    offer: ChoiceOffer;
    name: string;
    value: string;
    frozen: boolean;
    change: (value: string) => void;
    question?: string;
    labelledBy?: string;
    errors?: string[];
}) {
    const errorId = useId();
    if (offer.empty)
        return (
            <p className={recipes.picks.empty}>
                {offer.takesSeveral
                    ? "Nothing is available to choose here."
                    : "No options are available yet. Other choices can make options available here."}
            </p>
        );
    return (
        <fieldset
            className={recipes.picks.root}
            aria-labelledby={labelledBy}
            aria-invalid={errors.length ? true : undefined}
            aria-describedby={errors.length ? errorId : undefined}
        >
            {errors.length > 0 && <FieldErrors errors={errors} id={errorId} />}
            {offer.groups.map((group, index) =>
                offer.takesSeveral ? (
                    <fieldset key={index}>
                        {group.name && (
                            <legend className={recipes.picks.legend}>
                                {group.name}{" "}
                                <span className={recipes.picks.caption}>
                                    {group.caption}
                                </span>
                            </legend>
                        )}
                        <ul className={recipes.picks.list}>
                            {group.options.map((option) => (
                                <li
                                    key={option.key}
                                    className={recipes.picks.option}
                                >
                                    {option.band && (
                                        <span className={recipes.picks.band}>
                                            {option.band}
                                        </span>
                                    )}
                                    <span className={recipes.picks.body}>
                                        <span className={recipes.picks.name}>
                                            {option.name}
                                        </span>
                                        {option.summary && (
                                            <span
                                                className={
                                                    recipes.picks.summary
                                                }
                                            >
                                                {option.summary}
                                            </span>
                                        )}
                                        {option.control === "both" &&
                                        option.rating !==
                                            option.removalRating ? (
                                            <>
                                                <span
                                                    className={
                                                        recipes.picks.rating
                                                    }
                                                >
                                                    Rating per added pick{" "}
                                                    {option.rating}¢
                                                </span>
                                                <span
                                                    className={
                                                        recipes.picks
                                                            .removalRating
                                                    }
                                                >
                                                    Rating of next removed pick{" "}
                                                    {option.removalRating}¢
                                                </span>
                                            </>
                                        ) : (
                                            !!option.rating && (
                                                <span
                                                    className={
                                                        recipes.picks.rating
                                                    }
                                                >
                                                    Rating {option.rating}¢
                                                </span>
                                            )
                                        )}
                                        {option.remark && (
                                            <span
                                                className={recipes.picks.remark}
                                            >
                                                {option.remark}
                                            </span>
                                        )}
                                    </span>
                                    {["remove", "both"].includes(
                                        option.control,
                                    ) && (
                                        <Button
                                            type="submit"
                                            size="sm"
                                            variant="text-danger"
                                            disabled={frozen}
                                            data-intent="remove"
                                            data-thing={option.key}
                                            data-question={question}
                                            data-summary={`Remove ${option.name} — ${offer.label}.`}
                                            aria-label={`Remove ${option.name}`}
                                        >
                                            Remove
                                        </Button>
                                    )}
                                    {["choose", "both"].includes(
                                        option.control,
                                    ) && (
                                        <Button
                                            type="submit"
                                            size="sm"
                                            variant={
                                                group.lifted
                                                    ? "primary"
                                                    : "text"
                                            }
                                            disabled={frozen}
                                            data-intent="choose"
                                            data-thing={option.key}
                                            data-question={question}
                                            data-summary={`Add ${option.name} — ${offer.label}.`}
                                            aria-label={`Add ${option.name}${option.control === "both" ? " again" : ""}`}
                                        >
                                            Add
                                            {option.control === "both"
                                                ? " again"
                                                : ""}
                                        </Button>
                                    )}
                                </li>
                            ))}
                        </ul>
                    </fieldset>
                ) : (
                    <RadioCards
                        key={index}
                        legend={group.name}
                        description={group.caption}
                    >
                        {group.options.map((option) => (
                            <RadioCard
                                key={option.key}
                                name={name}
                                value={option.key}
                                label={option.name}
                                description={option.remark}
                                checked={value === option.key}
                                disabled={frozen}
                                wrap={false}
                                onChange={() => change(option.key)}
                                details={
                                    option.summary || option.rating ? (
                                        <>
                                            {option.summary && (
                                                <span className="block">
                                                    {option.summary}
                                                </span>
                                            )}
                                            {!!option.rating && (
                                                <Text
                                                    as="span"
                                                    variant="muted"
                                                    className="block"
                                                >
                                                    Rating {option.rating}¢
                                                </Text>
                                            )}
                                        </>
                                    ) : undefined
                                }
                            />
                        ))}
                    </RadioCards>
                ),
            )}
        </fieldset>
    );
}

function recoveryCommand(props: ChoiceWorkflowProps): {
    href: string;
    blocked: boolean;
} {
    if (props.blocks !== undefined)
        return { href: props.commandHref, blocked: false };
    try {
        const retained = new URLSearchParams(
            sessionStorage.getItem(props.recoveryKey) ?? "",
        );
        const stored = retained.get("__choice_command");
        if (!stored || retained.get("__workflow_rejected") === "1")
            return { href: props.commandHref, blocked: false };
        const original = new URL(stored, window.location.href);
        const current = new URL(props.commandHref, window.location.href);
        const query = original.searchParams;
        const valid =
            stored.length <= 2048 &&
            original.origin === window.location.origin &&
            current.origin === window.location.origin &&
            original.pathname === current.pathname &&
            !original.hash &&
            !original.username &&
            !original.password &&
            Array.from(query.keys()).every((key) =>
                ["dialog", "display"].includes(key),
            ) &&
            query.getAll("dialog").length <= 1 &&
            query.getAll("display").length <= 1 &&
            (!query.has("dialog") || query.get("dialog") === "campaign") &&
            (!query.has("display") ||
                (query.get("dialog") === "campaign" &&
                    query.get("display") === "dialog"));
        return { href: valid ? stored : props.commandHref, blocked: !valid };
    } catch {
        return { href: props.commandHref, blocked: true };
    }
}

function ordinaryClick(event: MouseEvent<HTMLAnchorElement>) {
    return (
        !event.defaultPrevented &&
        event.button === 0 &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.shiftKey &&
        !event.altKey
    );
}

function outstanding(
    blocks: ChoiceWorkflowProps["blocks"],
    selected: Record<string, string>,
) {
    const required = new Map<string, ChoiceQuestion>();
    for (const block of blocks ?? []) {
        if (block.skippable) continue;
        for (const q of block.questions)
            if (!q.settled && !selected[q.key]) required.set(q.key, q);
    }
    const open = Array.from(required.values());
    return new Intl.ListFormat("en-GB").format(
        open.map((q) =>
            open.some((other) => other.key !== q.key && other.label === q.label)
                ? q.label + " for " + q.bearer
                : q.label,
        ),
    );
}

export function ChoiceWorkflow(
    initial: ChoiceWorkflowProps & {
        onNavigate?: (url: string) => void;
        onReload?: () => void;
        navigation?: ChoiceNavigation;
    },
) {
    const { navigation } = initial;
    const [refreshed, setRefreshed] = useState<ChoiceWorkflowProps | null>(
        null,
    );
    const props = {
        ...(refreshed ?? initial),
        onNavigate: initial.onNavigate,
        onReload: initial.onReload,
    };
    const { roll } = props;
    const [showFieldErrors, setShowFieldErrors] = useState(true);
    const completedPage = useRef<ChoiceWorkflowProps | null>(null);
    const formRef = useRef<HTMLFormElement>(null);
    useLayoutEffect(() => {
        const form = formRef.current;
        if (refreshed?.dialog && form && !form.contains(document.activeElement))
            form.querySelector<HTMLElement>(
                "button:not([disabled]), input:not([type=hidden]):not([disabled])",
            )?.focus();
    }, [refreshed]);
    const ownRollId = useId();
    const [busyControl, setBusyControl] = useState<string | null>(null);
    const [arrivalRecovery, setArrivalRecovery] = useState(() =>
        prepareArrivalRecovery(props),
    );
    const [command, setCommand] = useState(() => recoveryCommand(props));
    const [restoring, setRestoring] = useState(false);
    const restoreRequested = useRef(false);
    const reload = useCallback(() => {
        if (restoreRequested.current) return;
        restoreRequested.current = true;
        setRestoring(true);
        (initial.onReload ?? (() => window.location.reload()))();
    }, [initial.onReload]);
    useEffect(() => {
        if (props.blocks === undefined) return;
        const restore = (event: PageTransitionEvent) => {
            if (event.persisted) reload();
        };
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, [props.blocks, reload]);
    const submittedIntent = useRef("");
    const control = useRef<HTMLElement | null>(null);
    const savedTarget = useRef("");
    const confirmation = useRef("");
    function adopt(page: ChoiceWorkflowProps) {
        const recovery = prepareArrivalRecovery(page);
        setCommand(recoveryCommand(page));
        setArrivalRecovery(recovery);
        setRefreshed(page);
        workflow.setValues(recovery.values);
        setShowFieldErrors(false);
    }
    const workflow = useWorkflowForm({
        ...props,
        commandHref: command.href,
        onReload: reload,
        refreshSession: navigation?.origin
            ? async () => {
                  const fresh = await readChoice(
                      localUrl(props.recoveryHref),
                      props,
                      new AbortController().signal,
                  );
                  if (
                      fresh instanceof URL ||
                      fresh.recoveryKey !== props.recoveryKey
                  )
                      throw new Error();
                  return fresh.csrfToken;
              }
            : undefined,
        values:
            props.blocks === undefined
                ? {
                      ...arrivalRecovery.values,
                      __choice_command: props.commandHref,
                  }
                : arrivalRecovery.values,
        optionalRecoveryFields: [
            "summary",
            "__choice_command",
            "__choice_scope",
            "__choice_revision",
        ],
        initialConflict: props.terminal,
        interpret(status, data) {
            if (status === 200 && props.dialog && data.page !== undefined) {
                if (
                    !isDialogPage(data.page, props, workflow.values.request_key)
                )
                    return null;
                completedPage.current = data.page;
                return { kind: "completed" };
            }
            if (status === 200 && typeof data.nextUrl === "string") {
                localUrl(data.nextUrl);
                if (
                    props.blocks &&
                    ["choose", "remove"].includes(submittedIntent.current)
                ) {
                    keepSiblings(props, workflow.values, data.nextUrl);
                }
                retainArrivalReturn(
                    props,
                    data.nextUrl,
                    submittedIntent.current,
                );
                if (navigation) {
                    savedTarget.current = data.nextUrl;
                    confirmation.current =
                        typeof data.notice === "string" ? data.notice : "";
                    return { kind: "completed" };
                }
                return { kind: "saved", nextUrl: data.nextUrl };
            }
            if (
                status === 409 &&
                data.code === "choice_unavailable" &&
                fieldErrors(data.errors)
            ) {
                setShowFieldErrors(true);
                return { kind: "conflict", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors)) {
                setShowFieldErrors(true);
                return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
        onComplete() {
            if (navigation) {
                if (confirmation.current)
                    showSuccessToast(confirmation.current);
                navigation.saved(savedTarget.current, adopt, control.current);
                return;
            }
            const page = completedPage.current;
            if (!page) return;
            // Keep the mounted dialog while adopting fresh issued form values.
            adopt(page);
            window.history.replaceState(
                window.history.state,
                "",
                page.recoveryHref,
            );
        },
    });
    const isArrivals = props.blocks !== undefined;
    const values = workflow.values;
    let selected: Record<string, string> = {};
    try {
        const decoded: unknown = JSON.parse(values.selection || "{}");
        if (decoded && typeof decoded === "object" && !Array.isArray(decoded))
            selected = decoded as Record<string, string>;
    } catch {
        /* The server validates a retained selection before writing. */
    }
    const frozen =
        workflow.frozen ||
        arrivalRecovery.blocked ||
        command.blocked ||
        restoring;
    function remember() {
        try {
            holdAnswers(props, values);
        } catch {
            // The confirmed choices remain available from Django.
        }
    }
    useLayoutEffect(() => {
        navigation?.lock(frozen, props.blocks ? remember : undefined);
    });
    function update(name: string, value: string) {
        workflow.clearFieldError(name);
        workflow.setValues((current) => ({ ...current, [name]: value }));
    }
    function save(event: FormEvent<HTMLFormElement>) {
        if (
            arrivalRecovery.blocked ||
            command.blocked ||
            navigation?.loading ||
            workflow.pending ||
            restoreRequested.current
        ) {
            event.preventDefault();
            return;
        }
        if (arrivalRecovery.draftKey) {
            try {
                sessionStorage.removeItem(arrivalRecovery.draftKey);
            } catch {
                /* The command controller still verifies storage before sending. */
            }
        }
        const submitter = (event.nativeEvent as SubmitEvent).submitter;
        control.current = submitter;
        setBusyControl(
            submitter instanceof HTMLElement
                ? (submitter.dataset.busyId ?? null)
                : null,
        );
        if (workflow.uncertain) submittedIntent.current = values.act;
        if (!workflow.uncertain) {
            const button = (event.nativeEvent as SubmitEvent).submitter;
            const intent =
                button instanceof HTMLButtonElement
                    ? button.dataset.intent
                    : undefined;
            const thing =
                button instanceof HTMLButtonElement
                    ? (button.dataset.thing ?? "")
                    : "";
            const question =
                button instanceof HTMLButtonElement
                    ? (button.dataset.question ?? "")
                    : "";
            const summary =
                button instanceof HTMLButtonElement
                    ? (button.dataset.summary ?? "")
                    : "";
            const next: Record<string, string> = {
                ...values,
                act: intent ?? (isArrivals ? "continue" : "choose"),
                summary: summary || values.summary || "Save selected choices.",
            };
            if (!isArrivals) next.__choice_command = props.commandHref;
            submittedIntent.current = next.act;
            if (intent === "choose" && thing) next.thing = thing;
            next.remove = intent === "remove" ? thing : "";
            if (isArrivals) {
                next.choice = question;
                if (next.act === "continue") {
                    const names = new Map<string, string>();
                    for (const block of props.blocks!)
                        for (const asked of block.questions) {
                            const chosen = asked.offer.groups
                                .flatMap((group) => group.options)
                                .find(
                                    (option) =>
                                        option.key === selected[asked.key],
                                );
                            if (chosen)
                                names.set(
                                    asked.key,
                                    `${asked.label} for ${asked.bearer}: ${chosen.name}`,
                                );
                        }
                    next.summary = names.size
                        ? Array.from(names.values()).join("; ")
                        : "Continue without changing choices.";
                }
            }
            for (const [name, value] of Object.entries(next)) {
                const control = event.currentTarget.elements.namedItem(name);
                if (control instanceof HTMLInputElement) control.value = value;
            }
            workflow.setValues(next);
        }
        if (navigation) navigation.stamp(props.recoveryHref);
        else
            window.history.replaceState(
                window.history.state,
                "",
                props.recoveryHref,
            );
        return workflow.save(event);
    }
    function leave(url: string) {
        if (frozen) return;
        (
            navigation?.follow ??
            props.onNavigate ??
            ((href) => window.location.assign(href))
        )(url);
    }
    function openArrivalRoll(url: string, question: string) {
        if (frozen || !formRef.current || !arrivalRecovery.draftKey) return;
        try {
            holdAnswers(props, values, { url, question });
        } catch {
            workflow.recoverAt(url, formRef.current);
            return;
        }
        leave(url);
    }
    const visibleErrors = showFieldErrors ? workflow.errors : {};
    const rollErrors = props.rollTable ? visibleErrors.rolled : undefined;
    const manual = useRef<HTMLInputElement>(null);
    useEffect(() => {
        if (!frozen && rollErrors?.length) manual.current?.focus();
    }, [rollErrors, frozen]);
    const unplaced = Object.entries(visibleErrors).filter(
        ([key, messages]) =>
            messages !== rollErrors &&
            !(key === "thing" && props.offer && !props.offer.empty) &&
            !props.blocks?.some((block) =>
                block.questions.some(
                    (q) => key === "selection:" + q.key && !q.offer.empty,
                ),
            ),
    );
    const issues =
        Object.values(visibleErrors).filter((messages) => messages.length)
            .length - unplaced.filter(([, messages]) => messages.length).length;
    const hasErrors =
        !!workflow.notice ||
        unplaced.some(([, messages]) => messages.length) ||
        workflow.uncertain;
    const errors = hasErrors ? (
        <Alert
            ref={workflow.summary}
            tabIndex={-1}
            dismissible={false}
            tone="error"
        >
            <Stack spacing="compact">
                {workflow.notice && (
                    <p>
                        {workflow.needsSession
                            ? "Sign in with the same account, then try saving again."
                            : workflow.notice}
                    </p>
                )}
                {unplaced.map(([name, messages]) => (
                    <div key={name}>
                        {messages.map((message, index) => (
                            <p key={index}>{message}</p>
                        ))}
                    </div>
                ))}
                {workflow.uncertain && !workflow.conflicted && (
                    <p>
                        Submitted choice:{" "}
                        {values.summary || "Original selected choices"}
                    </p>
                )}
                {(workflow.uncertain || workflow.notice) && (
                    <InlineGroup>
                        {workflow.uncertain && !workflow.conflicted && (
                            <Button
                                type="submit"
                                variant="success"
                                disabled={
                                    workflow.pending ||
                                    restoring ||
                                    command.blocked
                                }
                            >
                                Retry save
                            </Button>
                        )}
                        {workflow.conflicted && (
                            <Button
                                type="button"
                                variant="primary"
                                disabled={restoring || command.blocked}
                                onClick={() =>
                                    workflow.review(
                                        navigation
                                            ? () => {
                                                  remember();
                                                  navigation.follow(
                                                      props.recoveryHref,
                                                  );
                                              }
                                            : props.back,
                                    )
                                }
                            >
                                {navigation
                                    ? "Review choices"
                                    : "Return to gang"}
                            </Button>
                        )}
                        {workflow.needsSession && !workflow.pending && (
                            <ButtonLink
                                href={props.signInHref}
                                target="_blank"
                                rel="noopener"
                                variant="ghost"
                            >
                                Sign in again
                            </ButtonLink>
                        )}
                        {!navigation?.origin &&
                            !!workflow.notice &&
                            !workflow.conflicted &&
                            !workflow.pending && (
                                <Button
                                    type="button"
                                    variant="ghost"
                                    disabled={restoring || command.blocked}
                                    onClick={() => {
                                        if (formRef.current)
                                            workflow.recoverAt(
                                                props.signInHref,
                                                formRef.current,
                                            );
                                    }}
                                >
                                    Sign in again
                                </Button>
                            )}
                    </InlineGroup>
                )}
            </Stack>
        </Alert>
    ) : null;
    const hidden = (
        <>
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {navigation?.origin && (
                <input
                    type="hidden"
                    name="__choice_inline_return"
                    value={navigation.origin.href}
                />
            )}
            {navigation?.origin?.editHref &&
                navigation.origin.editHref !== navigation.origin.href && (
                    <input
                        type="hidden"
                        name="__choice_inline_return"
                        value={navigation.origin.editHref}
                    />
                )}
            {Object.entries(values).map(([name, value]) => (
                <input key={name} type="hidden" name={name} value={value} />
            ))}
        </>
    );
    const remaining = outstanding(props.blocks, selected);
    const canContinue = isArrivals && !remaining;
    function follow(event: MouseEvent<HTMLAnchorElement>) {
        if (frozen) {
            event.preventDefault();
            return;
        }
        if (navigation && ordinaryClick(event)) {
            event.preventDefault();
            leave(event.currentTarget.href);
        }
    }
    const actions = (
        <FormActions
            issueCount={workflow.uncertain ? 0 : issues}
            issueRef={
                hasErrors || rollErrors?.length ? undefined : workflow.summary
            }
        >
            <ButtonLink href={props.back} variant="ghost" onClick={follow}>
                {props.offer?.takesSeveral ? "Done" : "Cancel"}
            </ButtonLink>
            {props.recoveryOnly ? null : isArrivals ? (
                <>
                    {props.skipHref && (
                        <ButtonLink
                            href={props.skipHref}
                            variant="ghost"
                            onClick={follow}
                        >
                            Skip
                        </ButtonLink>
                    )}
                    <Button
                        type="submit"
                        variant="success"
                        data-intent="continue"
                        disabled={frozen || !canContinue}
                    >
                        Continue
                    </Button>
                </>
            ) : props.offer && !props.offer.takesSeveral ? (
                <Button type="submit" variant="success" disabled={frozen}>
                    Save
                </Button>
            ) : null}
        </FormActions>
    );
    const content = (
        <>
            {hidden}
            {props.messages.map((message, index) => (
                <Alert key={index} tone={message.tone} dismissible>
                    {message.text}
                </Alert>
            ))}
            {command.blocked && (
                <Alert tone="error">
                    The earlier save could not be restored here. Reopen the
                    original choice to retry it.
                </Alert>
            )}
            {arrivalRecovery.blocked && (
                <Alert tone="error">
                    Your browser could not restore these choices. Check this
                    site’s storage settings, then reload.
                </Alert>
            )}
            {errors}
            {props.recoveryOnly ? (
                <p>
                    This choice is no longer available. Retry an unconfirmed
                    save to check its original result.
                </p>
            ) : isArrivals ? (
                <div className={recipes.nextPage.root}>
                    {props.blocks!.map((block, index) => (
                        <section
                            key={index}
                            className={recipes.arrivalBlock.root}
                        >
                            <div className={recipes.arrivalBlock.header}>
                                <SectionHeading level={2} variant="prominent">
                                    {block.heading}
                                </SectionHeading>
                                {block.description && (
                                    <div
                                        className={
                                            recipes.arrivalBlock.description
                                        }
                                    >
                                        {block.description
                                            .split(/\n\s*\n/)
                                            .map((paragraph, i) => (
                                                <p key={i}>
                                                    {paragraph
                                                        .split(/\r?\n/)
                                                        .map(
                                                            (
                                                                line,
                                                                lineIndex,
                                                            ) => (
                                                                <Fragment
                                                                    key={
                                                                        lineIndex
                                                                    }
                                                                >
                                                                    {lineIndex >
                                                                        0 && (
                                                                        <br />
                                                                    )}
                                                                    {line}
                                                                </Fragment>
                                                            ),
                                                        )}
                                                </p>
                                            ))}
                                    </div>
                                )}
                            </div>
                            {block.questions.map((question, questionIndex) => (
                                <FormSection
                                    boxed
                                    key={`${question.key}:${questionIndex}`}
                                >
                                    <div
                                        className={recipes.arrivalQuestion.root}
                                    >
                                        <div
                                            className={
                                                recipes.arrivalQuestion.header
                                            }
                                        >
                                            <SectionHeading
                                                level={3}
                                                id={question.headingId}
                                            >
                                                {question.label}{" "}
                                                <span
                                                    className={
                                                        recipes.arrivalQuestion
                                                            .caption
                                                    }
                                                >
                                                    for {question.bearer}
                                                </span>
                                            </SectionHeading>
                                            {selected[question.key] ? (
                                                <p
                                                    className={
                                                        recipes.arrivalQuestion
                                                            .status
                                                    }
                                                >
                                                    Continue to save this
                                                    choice.
                                                </p>
                                            ) : question.chosen ? (
                                                <p
                                                    className={
                                                        recipes.arrivalQuestion
                                                            .status
                                                    }
                                                >
                                                    Chosen: {question.chosen}
                                                </p>
                                            ) : (
                                                !question.settled && (
                                                    <p
                                                        className={
                                                            recipes
                                                                .arrivalQuestion
                                                                .status
                                                        }
                                                    >
                                                        Not chosen yet.
                                                    </p>
                                                )
                                            )}
                                            {question.rollHref && (
                                                <p
                                                    className={
                                                        recipes.arrivalQuestion
                                                            .status
                                                    }
                                                >
                                                    <Link
                                                        href={question.rollHref}
                                                        onClick={(event) => {
                                                            if (frozen)
                                                                return event.preventDefault();
                                                            if (
                                                                !ordinaryClick(
                                                                    event,
                                                                )
                                                            )
                                                                return;
                                                            event.preventDefault();
                                                            openArrivalRoll(
                                                                question.rollHref,
                                                                question.key,
                                                            );
                                                        }}
                                                    >
                                                        Roll for this choice
                                                    </Link>
                                                </p>
                                            )}
                                        </div>
                                        <Offer
                                            offer={question.offer}
                                            errors={
                                                visibleErrors[
                                                    "selection:" + question.key
                                                ]
                                            }
                                            name={`display-${index}-${question.key}`}
                                            question={question.key}
                                            labelledBy={question.headingId}
                                            value={
                                                selected[question.key] ??
                                                question.offer.groups
                                                    .flatMap(
                                                        (group) =>
                                                            group.options,
                                                    )
                                                    .find(
                                                        (option) =>
                                                            option.current,
                                                    )?.key ??
                                                ""
                                            }
                                            frozen={frozen}
                                            change={(value) => {
                                                workflow.clearFieldError(
                                                    "selection:" + question.key,
                                                );
                                                update(
                                                    "selection",
                                                    JSON.stringify({
                                                        ...selected,
                                                        [question.key]: value,
                                                    }),
                                                );
                                            }}
                                        />
                                    </div>
                                </FormSection>
                            ))}
                        </section>
                    ))}
                    {!canContinue && (
                        <p className={recipes.nextPage.hint}>
                            Choose {remaining} to continue.
                        </p>
                    )}
                </div>
            ) : (
                <>
                    {roll && (
                        <RollResult
                            total={roll.total}
                            dice={roll.dice}
                            faces={roll.faces}
                            description={
                                <>
                                    {roll.applied ? (
                                        `Already applied: ${roll.applied}. Roll again for another result.`
                                    ) : roll.landed.length ? (
                                        <>
                                            {roll.threshold
                                                ? "High enough for"
                                                : "Landed on"}{" "}
                                            {roll.landed.map((name, index) => (
                                                <span key={index}>
                                                    {index > 0 && ", "}
                                                    <strong
                                                        className={
                                                            recipes.rollResult
                                                                .landing
                                                        }
                                                    >
                                                        {name}
                                                    </strong>
                                                </span>
                                            ))}
                                            .
                                        </>
                                    ) : (
                                        `This table has no result for ${roll.total}.`
                                    )}{" "}
                                    {roll.entered && "Manual roll."}
                                </>
                            }
                            actions={
                                !roll.applied && (
                                    <>
                                        {roll.add && (
                                            <Button
                                                type="submit"
                                                variant="primary"
                                                className={
                                                    recipes.rollResult.add
                                                }
                                                disabled={frozen}
                                                data-intent="choose"
                                                data-thing={roll.add.key}
                                                data-summary={`Add ${roll.add.name} from roll ${roll.total}.`}
                                            >
                                                Add {roll.add.name}
                                            </Button>
                                        )}
                                        <Button
                                            type="submit"
                                            variant="ghost"
                                            size="sm"
                                            disabled={frozen}
                                            data-intent="roll"
                                            data-summary={`Roll ${roll.dice} again.`}
                                        >
                                            Roll again
                                        </Button>
                                    </>
                                )
                            }
                        />
                    )}
                    {props.rollTable && (
                        <FormSection
                            boxed
                            title="Roll"
                            description="The roll is recorded in the gang’s history immediately, whether or not you choose a result."
                        >
                            <div className={recipes.rollTable.root}>
                                <Button
                                    type="submit"
                                    variant="primary"
                                    disabled={frozen}
                                    data-intent="roll"
                                    data-summary={`Roll ${props.rollTable.dice}.`}
                                >
                                    Roll a {props.rollTable.dice}
                                </Button>
                                <div
                                    role="separator"
                                    className={recipes.rollTable.divider}
                                >
                                    <span className={recipes.divider.line} />
                                    <span className={recipes.divider.label}>
                                        or
                                    </span>
                                    <span className={recipes.divider.line} />
                                </div>
                                <span
                                    className={
                                        recipes.rollTable.verticalDivider
                                    }
                                    aria-hidden="true"
                                />
                                <div className={recipes.rollTable.manual}>
                                    <div
                                        className={
                                            recipes.rollTable.inputWrapper
                                        }
                                    >
                                        <Input
                                            ref={manual}
                                            type="number"
                                            inputMode="numeric"
                                            value={values.rolled || ""}
                                            disabled={frozen}
                                            placeholder={`Your own roll (${props.rollTable.lowest}–${props.rollTable.highest})`}
                                            aria-label="The roll you made yourself"
                                            aria-invalid={
                                                rollErrors?.length
                                                    ? true
                                                    : undefined
                                            }
                                            aria-describedby={
                                                rollErrors?.length
                                                    ? ownRollId + "-errors"
                                                    : undefined
                                            }
                                            onChange={(event) =>
                                                update(
                                                    "rolled",
                                                    event.target.value,
                                                )
                                            }
                                            onKeyDown={(event) => {
                                                if (event.key === "Enter") {
                                                    event.preventDefault();
                                                    const button =
                                                        document.getElementById(
                                                            ownRollId,
                                                        );
                                                    if (
                                                        button instanceof
                                                        HTMLButtonElement
                                                    )
                                                        event.currentTarget.form?.requestSubmit(
                                                            button,
                                                        );
                                                }
                                            }}
                                        />
                                    </div>
                                    <Button
                                        id={ownRollId}
                                        type="submit"
                                        variant="default"
                                        disabled={frozen}
                                        data-intent="enter"
                                        data-summary={`Record own roll ${values.rolled || ""}.`}
                                    >
                                        Enter
                                    </Button>
                                </div>
                            </div>
                            {rollErrors?.length ? (
                                <FieldErrors
                                    id={ownRollId + "-errors"}
                                    errors={rollErrors}
                                />
                            ) : null}
                        </FormSection>
                    )}
                    {(props.roll || props.rollTable) && (
                        <div
                            role="separator"
                            className={`${recipes.divider.root} py-6`}
                        >
                            <span className={recipes.divider.line} />
                            <span className={recipes.divider.label}>
                                or add a result by hand
                            </span>
                            <span className={recipes.divider.line} />
                        </div>
                    )}
                    {props.offer && (
                        <FormSection boxed>
                            <Offer
                                offer={props.offer}
                                name="display-choice"
                                errors={visibleErrors.thing}
                                value={values.thing || ""}
                                frozen={frozen}
                                change={(value) => {
                                    update("thing", value);
                                    const label = props
                                        .offer!.groups.flatMap(
                                            (group) => group.options,
                                        )
                                        .find(
                                            (option) => option.key === value,
                                        )?.name;
                                    update(
                                        "summary",
                                        `Choose ${label || value} — ${props.offer!.label}.`,
                                    );
                                }}
                            />
                        </FormSection>
                    )}
                </>
            )}
        </>
    );
    if (props.dialog)
        return (
            <BusyControlScope value={workflow.pending ? busyControl : null}>
                <Dialog
                    title={props.title}
                    lead={props.lead}
                    pending={frozen}
                    onDismiss={() => leave(props.back)}
                    onSubmit={save}
                    formProps={{
                        ref: formRef,
                        method: "post",
                        action: props.action,
                    }}
                >
                    {content}
                    {actions}
                </Dialog>
            </BusyControlScope>
        );
    return (
        <BusyControlScope
            value={workflow.pending || navigation?.loading ? busyControl : null}
        >
            <WorkflowPage
                ref={formRef}
                headingRef={navigation?.heading}
                title={props.title}
                lead={props.lead}
                action={props.action}
                method="post"
                onSubmit={save}
                aria-busy={workflow.pending}
                breadcrumb={
                    <Breadcrumbs
                        items={[
                            { label: <UserLink {...props.owner} /> },
                            {
                                label:
                                    navigation?.origin?.href === props.back
                                        ? navigation.origin.title
                                        : props.gangName,
                                href: props.back,
                                onClick: follow,
                            },
                            { label: props.title },
                        ]}
                    />
                }
                trailing={
                    props.switcher ? (
                        <QuickSwitcher
                            {...props.switcher}
                            disabled={frozen || navigation?.loading}
                            onFollow={
                                navigation?.origin?.editHref ? leave : undefined
                            }
                        />
                    ) : undefined
                }
                footer={actions}
            >
                {content}
            </WorkflowPage>
        </BusyControlScope>
    );
}
