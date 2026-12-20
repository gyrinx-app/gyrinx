import {
    useEffect,
    useId,
    useRef,
    useState,
    type ComponentProps,
    type MouseEvent,
} from "react";
import { fieldErrors } from "../../http/command";
import {
    CommandConfirmation,
    type ConfirmActionProps,
} from "../../ui/Confirmation";
import {
    Alert,
    showSuccessToast,
    Breadcrumbs,
    ButtonLink,
    FieldErrors,
    FieldErrorSummary,
    FormActions,
    FormSection,
    Stack,
    WorkflowLayout,
    useWorkflowForm,
    type WorkflowResult,
    Badge,
    Button,
    Link,
    Text,
    UserLink,
    type BadgeMark,
    type FilterOption,
} from "../../ui";

import {
    GangFilters,
    matchingGangs,
    readFilters,
    writeFilters,
    type Filters,
} from "./GangFilters";

type Gang = {
    pk: string;
    name: string;
    href: string;
    unlimited: boolean;
    budgetHref: string;
    /** The owner's username, which the player filter matches. */
    owner: string;
    /** Owner label used in arbitrator views; absent for player views. */
    ownerLink: { name: string; href: string; badge: string | null } | null;
    wealth: number;
    /** Lower-case name and owner, which the search matches. */
    search: string;
    playing: boolean;
    revision: string;
    removeHref: string;
};

export type CampaignGangPickerProps = {
    action: string;
    csrfToken: string;
    requestKey: string;
    viewer: string;
    campaignName: string;
    campaignHref: string;
    campaignsHref: string;
    owner: ComponentProps<typeof UserLink> | null;
    budget: number | null;
    errors: string[];
    createHref: string;
    gangs: Gang[];
    badges: Record<string, BadgeMark>;
    playerOptions: FilterOption[];
    /** The richest gang's wealth: the top of the wealth range. */
    wealthCeiling: number;
};

type Removal = ConfirmActionProps & {
    command: NonNullable<ConfirmActionProps["command"]>;
};
type Result = { focusGang: string; warnings: string[]; joined?: Gang };

function isPicker(
    value: unknown,
    original: CampaignGangPickerProps,
): value is CampaignGangPickerProps {
    if (!value || typeof value !== "object") return false;
    const data = value as Partial<CampaignGangPickerProps>;
    return (
        data.action === original.action &&
        data.viewer === original.viewer &&
        typeof data.requestKey === "string" &&
        typeof data.csrfToken === "string" &&
        typeof data.wealthCeiling === "number" &&
        Array.isArray(data.gangs) &&
        Array.isArray(data.playerOptions) &&
        !!data.badges
    );
}

export function CampaignGangPicker(initial: CampaignGangPickerProps) {
    const [picker, setPicker] = useState(initial);
    return (
        <Picker key={picker.requestKey} initial={picker} onReview={setPicker} />
    );
}

function Picker({
    initial,
    onReview,
}: {
    initial: CampaignGangPickerProps;
    onReview: (picker: CampaignGangPickerProps) => void;
}) {
    const [props, setProps] = useState(initial);
    const [filters, setFilters] = useState(() =>
        readFilters(initial.playerOptions),
    );
    // Only reset the menu's draft when replacing the filters from outside it.
    const [filterReset, setFilterReset] = useState(0);
    const { hidePlaying } = filters;
    const [result, setResult] = useState<Result | null>(null);
    const [removing, setRemoving] = useState<Removal | null>(null);
    const [removeId, setRemoveId] = useState(() =>
        new URLSearchParams(location.search).get("remove"),
    );
    const [reload, setReload] = useState(0);
    const [failure, setFailure] = useState("");
    const [reviewing, setReviewing] = useState(false);
    const [selected, setSelected] = useState("");
    const feedback = useRef<HTMLDivElement>(null);
    const focusId = useId();
    const submitting = useRef(false);
    const joining = useRef("");
    const workflow = useWorkflowForm({
        commandHref: props.action,
        csrfToken: props.csrfToken,
        errors: { gang: props.errors },
        values: { request_key: props.requestKey },
        recoveryKey: `n26:enrol:${props.viewer}:${props.action}`,
        interpret(status, data): WorkflowResult | null {
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            if (
                status !== 200 ||
                data.requestKey !== workflow.values.request_key ||
                !update(data, joining.current)
            )
                return null;
            return { kind: "updated" };
        },
    });
    const frozen = workflow.frozen || !!removeId || reviewing;

    function update(data: Record<string, unknown>, joined?: string) {
        if (
            !isPicker(data.picker, props) ||
            data.picker.requestKey === workflow.values.request_key ||
            typeof data.notice !== "string" ||
            !Array.isArray(data.warnings) ||
            !data.warnings.every((item) => typeof item === "string")
        )
            return false;
        const changed = joined ?? removeId;
        const index = shown.findIndex((row) => row.pk === changed);
        const nextFilters = readFilters(data.picker.playerOptions);
        const available = matchingGangs(data.picker, nextFilters);
        const target =
            available.find((row) => row.pk === changed) ??
            available[index] ??
            available.at(-1);
        setResult({
            focusGang: target?.pk ?? "",
            warnings: data.warnings,
            joined: data.picker.gangs.find(
                (gang) => gang.pk === joined && gang.removeHref,
            ),
        });
        setProps(data.picker);
        setFilters(nextFilters);
        setSelected("");
        workflow.setValues({ request_key: data.picker.requestKey });
        showSuccessToast(data.notice);
        return true;
    }

    function add(gang: Gang) {
        if (frozen) return;
        setFailure("");
        setResult(null);
        workflow.clearFieldError("gang");
        setSelected(gang.pk);
        joining.current = gang.pk;
        void workflow.submit(
            new URLSearchParams({
                ...workflow.values,
                gang: gang.pk,
                revision: gang.revision,
            }),
            new URLSearchParams({ name: gang.name }),
        );
    }

    async function review() {
        setReviewing(true);
        try {
            const response = await fetch(props.action, {
                headers: { Accept: "application/json" },
                redirect: "error",
            });
            const fresh: unknown = await response.json();
            if (!response.ok || !isPicker(fresh, props)) throw new Error();
            if (workflow.conflicted) workflow.review(() => onReview(fresh));
            else onReview(fresh);
        } catch {
            setFailure("Could not refresh the list. Try again.");
        } finally {
            setReviewing(false);
        }
    }

    function filter(patch: Partial<Filters>) {
        const next = { ...filters, ...patch };
        setFilters(next);
        writeFilters(next);
    }

    function showRemoval(event: MouseEvent<HTMLAnchorElement>, gang: Gang) {
        if (
            event.metaKey ||
            event.ctrlKey ||
            event.altKey ||
            event.shiftKey ||
            event.button
        )
            return;
        event.preventDefault();
        if (frozen) return;
        const url = new URL(location.href);
        url.searchParams.set("remove", gang.pk);
        history.pushState({ picker: true }, "", url);
        setFailure("");
        setRemoveId(gang.pk);
    }

    function dismiss() {
        setRemoving(null);
        setRemoveId(null);
        const url = new URL(location.href);
        url.searchParams.delete("remove");
        if (history.state?.picker) history.back();
        else history.replaceState(history.state, "", url);
    }
    useEffect(() => {
        function restore() {
            const url = new URL(location.href);
            if (submitting.current && removeId) {
                url.searchParams.set("remove", removeId);
                history.pushState({ picker: true }, "", url);
                return;
            }
            setFilters(readFilters(props.playerOptions));
            setFilterReset((n) => n + 1);
            setRemoveId(url.searchParams.get("remove"));
            setRemoving(null);
        }
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, [removeId, props.playerOptions]);
    useEffect(() => {
        if (!removeId) return;
        const href = props.gangs.find(
            (gang) => gang.pk === removeId,
        )?.removeHref;
        let active = true;
        async function load() {
            try {
                if (!href) throw new Error();
                const response = await fetch(href, {
                    headers: { Accept: "application/json" },
                    redirect: "error",
                    cache: "no-store",
                });
                const page = await response.json();
                if (
                    !response.ok ||
                    page.action !== href ||
                    page.command?.viewer !== props.viewer ||
                    !page.command?.requestKey
                )
                    throw new Error();
                if (active) setRemoving(page);
            } catch {
                if (!active) return;
                setFailure(
                    "Could not check this gang's current membership. Refresh the list and try again.",
                );
                dismiss();
            }
        }
        void load();
        return () => {
            active = false;
        };
    }, [removeId, reload, props]);
    useEffect(() => {
        if (!result) return;
        if (result.warnings.length) feedback.current?.focus();
        else
            (
                document.getElementById(focusId) ??
                feedback.current?.querySelector("a")
            )?.focus();
    }, [result, focusId]);

    const shown = matchingGangs(props, filters);
    const total = props.gangs.length;

    const retained = workflow.recoveredSubmission;
    const inline =
        !workflow.frozen && shown.some((row) => row.pk === selected)
            ? (workflow.errors.gang ?? [])
            : [];
    const errors = [
        workflow.notice,
        ...Object.entries(workflow.errors).flatMap(([field, messages]) =>
            field === "gang" && inline.length ? [] : messages,
        ),
    ].filter(Boolean);
    const joined = result?.joined;
    return (
        <WorkflowLayout
            title={`Add a gang to ${props.campaignName}`}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(props.owner
                            ? [{ label: <UserLink {...props.owner} /> }]
                            : []),
                        { label: "Campaigns", href: props.campaignsHref },
                        { label: props.campaignName, href: props.campaignHref },
                        { label: "Add a gang" },
                    ]}
                />
            }
            footer={
                <FormActions>
                    <ButtonLink href={props.campaignHref + "#gangs"}>
                        Back to campaign
                    </ButtonLink>
                </FormActions>
            }
        >
            {props.budget !== null && (
                <Text variant="supporting">
                    The campaign's joining budget is {props.budget}¢. Adding a
                    gang does not change its credits budget.
                </Text>
            )}
            <FormSection boxed>
                <Stack spacing="standard">
                    <GangFilters
                        filters={filters}
                        reset={filterReset}
                        picker={props}
                        onChange={filter}
                    />
                    <Text variant="supporting">
                        <span className="font-semibold text-ink-900 tabular-nums dark:text-ink-100">
                            {shown.length}
                        </span>{" "}
                        of {total} gang{total === 1 ? "" : "s"}
                    </Text>

                    {result &&
                        (result.warnings.length > 0 ||
                            (joined && hidePlaying)) && (
                            <div ref={feedback} tabIndex={-1}>
                                {result.warnings.length > 0 && (
                                    <Alert tone="warning" dismissible={false}>
                                        {result.warnings.map((warning) => (
                                            <p key={warning}>{warning}</p>
                                        ))}
                                    </Alert>
                                )}
                                {joined && hidePlaying && (
                                    <ButtonLink
                                        size="sm"
                                        variant="ghost"
                                        href={joined.removeHref}
                                        onClick={(event) =>
                                            showRemoval(event, joined)
                                        }
                                    >
                                        Remove {joined.name}
                                    </ButtonLink>
                                )}
                            </div>
                        )}
                    {failure && (
                        <Alert tone="error" dismissible={false}>
                            {failure}{" "}
                            {!workflow.conflicted && (
                                <Button
                                    onClick={review}
                                    busy={reviewing}
                                    disabled={workflow.frozen || reviewing}
                                >
                                    Refresh gangs
                                </Button>
                            )}
                        </Alert>
                    )}
                    {errors.length > 0 && (
                        <FieldErrorSummary
                            ref={workflow.summary}
                            aria-label="Membership errors"
                        >
                            <FieldErrors errors={errors} />
                            {workflow.conflicted ? (
                                <Button
                                    onClick={review}
                                    busy={reviewing}
                                    disabled={reviewing}
                                >
                                    Review gangs
                                </Button>
                            ) : workflow.uncertain ? (
                                <Button
                                    disabled={workflow.pending}
                                    busy={workflow.pending}
                                    onClick={() => {
                                        joining.current =
                                            retained?.body.get("gang") ??
                                            selected;
                                        void workflow.submit(
                                            new URLSearchParams(),
                                        );
                                    }}
                                >
                                    Retry adding{" "}
                                    {retained?.labels.get("name") ??
                                        props.gangs.find(
                                            (row) => row.pk === selected,
                                        )?.name ??
                                        "gang"}
                                </Button>
                            ) : null}
                        </FieldErrorSummary>
                    )}
                    <ul aria-label="Gangs" className="flex flex-col">
                        {shown.map((gang) => (
                            <GangRow
                                key={gang.pk}
                                gang={gang}
                                focusId={
                                    result?.focusGang === gang.pk
                                        ? focusId
                                        : undefined
                                }
                                badges={props.badges}
                                onRemove={showRemoval}
                                onAdd={add}
                                pending={
                                    selected === gang.pk && workflow.pending
                                }
                                loading={gang.pk === removeId && !removing}
                                frozen={frozen}
                                errors={gang.pk === selected ? inline : []}
                                issueRef={workflow.summary}
                            />
                        ))}
                    </ul>
                    {!total ? (
                        <Alert
                            tone="info"
                            title="No gangs yet"
                            dismissible={false}
                        >
                            {props.createHref ? (
                                <>
                                    You have no gangs to add.{" "}
                                    <Link href={props.createHref}>
                                        Create one
                                    </Link>{" "}
                                    first.
                                </>
                            ) : (
                                "No one at this campaign's table has a gang yet."
                            )}
                        </Alert>
                    ) : (
                        shown.length === 0 && (
                            <div className="py-6 text-center">
                                <Text variant="supporting">
                                    No gangs match that.
                                </Text>
                                <Button
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => {
                                        filter({
                                            query: "",
                                            people: null,
                                            min: 0,
                                            max: null,
                                            hidePlaying: false,
                                        });
                                        setFilterReset((n) => n + 1);
                                    }}
                                >
                                    Show all gangs
                                </Button>
                            </div>
                        )
                    )}
                </Stack>
            </FormSection>
            {removing?.command && (
                <CommandConfirmation
                    page={removing}
                    command={removing.command}
                    key={removing.command.requestKey}
                    dialog={{
                        href: removing.action + "?picker=1",
                        onPending: (value) => {
                            submitting.current = value;
                        },
                        onDismiss: dismiss,
                        onReview: () => setReload((i) => i + 1),
                        onUpdated: (data) => {
                            if (!update(data)) return false;
                            dismiss();
                            return true;
                        },
                    }}
                />
            )}
        </WorkflowLayout>
    );
}

function GangRow({
    gang,
    focusId,
    badges,
    onRemove,
    onAdd,
    pending,
    loading,
    frozen,
    errors,
    issueRef,
}: {
    gang: Gang;
    focusId?: string;
    badges: CampaignGangPickerProps["badges"];
    onRemove: (event: MouseEvent<HTMLAnchorElement>, gang: Gang) => void;
    onAdd: (gang: Gang) => void;
    pending: boolean;
    loading: boolean;
    frozen: boolean;
    errors: string[];
    issueRef: ComponentProps<typeof FormActions>["issueRef"];
}) {
    const errorId = "gang-error-" + gang.pk;
    return (
        <li className="flex flex-wrap items-center gap-2 border-b border-box-border/50 py-2 last:border-b-0">
            <div className="min-w-0 flex-1">
                <Link
                    href={gang.href}
                    tone="current"
                    className="text-base font-semibold"
                >
                    {gang.name}
                </Link>
                {gang.ownerLink && (
                    <span className="ml-1">
                        <Text as="span" variant="supporting">
                            <UserLink
                                name={gang.ownerLink.name}
                                href={gang.ownerLink.href}
                                badge={
                                    gang.ownerLink.badge
                                        ? badges[gang.ownerLink.badge]
                                        : null
                                }
                            />
                        </Text>
                    </span>
                )}
                {gang.unlimited && (
                    <>
                        <div className="mt-1">
                            <Text variant="supporting">
                                Unlimited credits: credit balances are not
                                tracked.
                            </Text>
                        </div>
                        {gang.budgetHref && (
                            <Text as="span" variant="small">
                                <Link href={gang.budgetHref}>
                                    Review credits budget
                                </Link>
                            </Text>
                        )}
                    </>
                )}
                {errors.length > 0 && (
                    <FieldErrors id={errorId} errors={errors} />
                )}
            </div>

            {gang.playing && !gang.removeHref && (
                <Badge color="ink">In a campaign</Badge>
            )}
            <Text variant="supporting" className="shrink-0 tabular-nums">
                {gang.wealth}¢
            </Text>
            {gang.removeHref ? (
                <ButtonLink
                    id={focusId}
                    href={gang.removeHref}
                    variant="ghost"
                    size="sm"
                    onClick={(event) => onRemove(event, gang)}
                    busy={loading}
                >
                    Remove
                </ButtonLink>
            ) : !gang.playing ? (
                <FormActions
                    className={errors.length ? "w-full" : ""}
                    issueCount={errors.length}
                    issueRef={issueRef}
                >
                    <Button
                        type="button"
                        name="gang"
                        id={focusId}
                        value={gang.pk}
                        size="sm"
                        variant="success"
                        busy={pending}
                        disabled={frozen}
                        onClick={() => onAdd(gang)}
                        aria-describedby={errors.length ? errorId : undefined}
                        aria-invalid={!!errors.length}
                    >
                        Add
                    </Button>
                </FormActions>
            ) : null}
        </li>
    );
}
