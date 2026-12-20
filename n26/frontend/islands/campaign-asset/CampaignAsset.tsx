import { useHoldingDialog } from "../../ui/AssetGang";
import {
    useContext,
    useEffect,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import {
    Breadcrumbs,
    ButtonLink,
    CardControlsContext,
    ChoiceDismiss,
    FormSection,
    IncomeTooltip,
    InlineError,
    InlineGroup,
    Link,
    PageFrame,
    Pagination,
    Stack,
    Text,
    runCampaignDialog,
    useCampaignDialogRequests,
    type CardChoiceControl,
    type IncomeTooltipProps,
    type PaginationData,
} from "../../ui";
import {
    TerritoryBoonChoices,
    type TerritoryBoonChoicesProps,
} from "./TerritoryBoonChoices";
import { useTerritoryChoices } from "./useTerritoryChoices";
import type { ChoiceContext, TerritoryRead } from "./territoryRead";

type Crumb = { label: string; href?: string };

export type AssetAction = {
    label: string;
    href: string;
    variant: "default" | "danger";
    dialog: boolean;
};

export type AssetDetails = {
    kind: string;
    catalogue: string;
    holder: string;
    holderHref: string;
    created: string;
    income: IncomeTooltipProps;
};

export type BoonChoice = CardChoiceControl & {
    chosen: string;
    dismissed: boolean;
};

export type BoonRow = {
    name: string;
    label: string;
    choices: BoonChoice[];
    effects: { name: string; text: string }[];
};

export type AssetBattle = {
    title: string;
    href: string;
    date: string;
    gangs: string;
    outcome: string;
    transferredTo: string;
};

export type OwnershipAct = {
    datetime: string;
    when: string;
    text: string;
};

export type CampaignAssetProps = {
    title: string;
    breadcrumbs: Crumb[];
    actions: AssetAction[];
    details: AssetDetails;
    editor: TerritoryBoonChoicesProps | null;
    choiceContext: ChoiceContext | null;
    boons: BoonRow[];
    battles: AssetBattle[];
    history: OwnershipAct[];
    pages: PaginationData | null;
    csrfToken: string;
};

type PageProps = CampaignAssetProps & {
    onOpenDialog?: (href: string) => Promise<void>;
    onNavigate?: (href: string) => void;
};

function choiceLabel(choice: BoonChoice) {
    if (choice.dismissed) return "Dismissed";
    if (choice.resolved) return choice.chosen || "—";
    if (!choice.href) return "—";
    if (choice.followsStatus) return "Resolve →";
    return "Choose";
}

function AssetActions({
    actions,
    onOpenDialog,
    onError,
}: {
    actions: AssetAction[];
    onOpenDialog: NonNullable<PageProps["onOpenDialog"]>;
    onError: (message: string) => void;
}) {
    const [pending, setPending] = useState(false);
    const requests = useCampaignDialogRequests();
    const firstAction = useRef<HTMLAnchorElement>(null);
    const previous = useRef(actions);
    useEffect(() => {
        // Assign and unassign replace the original link when the dialog closes.
        if (
            previous.current !== actions &&
            document.activeElement === document.body
        )
            firstAction.current?.focus();
        previous.current = actions;
    }, [actions]);
    async function open(href: string) {
        if (pending || requests.pending) return;
        setPending(true);
        onError("");
        try {
            await runCampaignDialog(() => onOpenDialog(href));
        } catch {
            onError("The form could not load. Reload the page and try again.");
        } finally {
            setPending(false);
        }
    }
    function activate(event: MouseEvent<HTMLAnchorElement>, href: string) {
        if (
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        event.preventDefault();
        void open(href);
    }
    const first = actions.find((action) => action.dialog);
    return actions.map((action) =>
        action.dialog ? (
            <ButtonLink
                key={action.label}
                href={action.href}
                size="sm"
                variant={action.variant}
                ref={first === action ? firstAction : undefined}
                busy={pending}
                onClick={(event) => activate(event, action.href)}
            >
                {action.label}
            </ButtonLink>
        ) : (
            <ButtonLink
                key={action.label}
                href={action.href}
                size="sm"
                variant={action.variant}
            >
                {action.label}
            </ButtonLink>
        ),
    );
}

function Details({ details }: { details: AssetDetails }) {
    return (
        <FormSection boxed title="Details">
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                    <Text as="dt" variant="supporting">
                        Asset type
                    </Text>
                    <Text as="dd" variant="strong" className="mt-1">
                        {details.kind}
                    </Text>
                </div>
                {details.catalogue && (
                    <div>
                        <Text as="dt" variant="supporting">
                            Catalogue entry
                        </Text>
                        <Text as="dd" variant="strong" className="mt-1">
                            {details.catalogue}
                        </Text>
                    </div>
                )}
                <div>
                    <Text as="dt" variant="supporting">
                        Held by
                    </Text>
                    <Text as="dd" variant="strong" className="mt-1">
                        {details.holder ? (
                            <Link href={details.holderHref}>
                                {details.holder}
                            </Link>
                        ) : (
                            "Unclaimed"
                        )}
                    </Text>
                </div>
                <div>
                    <Text as="dt" variant="supporting">
                        Income
                    </Text>
                    <Text as="dd" variant="strong" className="mt-1">
                        <IncomeTooltip {...details.income} />
                    </Text>
                </div>
            </dl>
            <Text variant="supporting">
                Added to the campaign {details.created}.
            </Text>
        </FormSection>
    );
}

type Choose = ReturnType<typeof useTerritoryChoices>["choose"];

function ChoiceValue({
    choice,
    choose,
}: {
    choice: BoonChoice;
    choose: Choose;
}) {
    const label = choiceLabel(choice);
    const controls = useContext(CardControlsContext);
    return (
        <div
            data-territory-choice={choice.key}
            role="group"
            aria-label={choice.label}
        >
            <InlineGroup>
                {choice.href && !choice.dismissed ? (
                    <ButtonLink
                        href={choice.href}
                        data-busy="off"
                        aria-disabled={controls?.frozen || undefined}
                        onClick={(event) => choose(event, choice)}
                        className="max-w-full whitespace-normal! text-left"
                    >
                        {label}
                    </ButtonLink>
                ) : (
                    <Text variant="small">{label}</Text>
                )}
                <ChoiceDismiss choice={choice} />
            </InlineGroup>
        </div>
    );
}

function Boons({ rows, choose }: { rows: BoonRow[]; choose: Choose }) {
    return (
        <div id="n26-territory-boons">
            <FormSection boxed title="Boons">
                <dl className="divide-y divide-box-border">
                    {rows.map((row, index) => (
                        <div
                            key={`${row.name}-${row.label}-${index}`}
                            className="grid min-w-0 grid-cols-1 items-center gap-2 py-3 first:pt-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] sm:gap-4"
                        >
                            <Text
                                as="dt"
                                variant="small"
                                className="min-w-0 break-words"
                            >
                                <Text as="span" variant="emphasis">
                                    {row.label ||
                                        row.choices[0]?.label ||
                                        row.name}
                                </Text>
                            </Text>
                            <dd className="min-w-0">
                                <Stack spacing="compact">
                                    {row.choices.map((choice) => (
                                        <ChoiceValue
                                            key={choice.key}
                                            choice={choice}
                                            choose={choose}
                                        />
                                    ))}
                                    {row.effects.map((effect) => (
                                        <Text key={effect.name} variant="small">
                                            <Text as="span" variant="muted">
                                                {effect.name}
                                            </Text>{" "}
                                            <span className="tabular-nums">
                                                {effect.text}
                                            </span>
                                        </Text>
                                    ))}
                                </Stack>
                            </dd>
                        </div>
                    ))}
                </dl>
            </FormSection>
        </div>
    );
}

function Battles({ kind, battles }: { kind: string; battles: AssetBattle[] }) {
    return (
        <FormSection title="Battles staked in">
            <ul className="divide-y divide-box-border">
                {battles.length === 0 ? (
                    <li>
                        <Text variant="supporting">
                            This {kind.toLowerCase()} has not been staked in a
                            battle.
                        </Text>
                    </li>
                ) : (
                    battles.map((battle) => (
                        <li key={battle.href} className="py-3 first:pt-0">
                            <Link href={battle.href}>{battle.title}</Link>
                            <Text variant="supporting" className="mt-1">
                                {battle.date} · {battle.gangs}
                            </Text>
                            <Text variant="small" className="mt-1">
                                {battle.outcome}
                            </Text>
                            {battle.transferredTo && (
                                <Text variant="supporting" className="mt-1">
                                    Transfer recorded to {battle.transferredTo}.
                                </Text>
                            )}
                        </li>
                    ))
                )}
            </ul>
        </FormSection>
    );
}

function History({
    history,
    pages,
}: {
    history: OwnershipAct[];
    pages: PaginationData | null;
}) {
    return (
        <FormSection title="Ownership history">
            <ol className="divide-y divide-box-border">
                {history.length === 0 ? (
                    <li>
                        <Text variant="supporting">
                            No ownership changes recorded.
                        </Text>
                    </li>
                ) : (
                    history.map((act, index) => (
                        <li
                            key={`${act.datetime}-${index}`}
                            className="flex flex-col gap-1 py-3 first:pt-0 sm:flex-row sm:gap-4"
                        >
                            <Text
                                as="time"
                                variant="supporting"
                                dateTime={act.datetime}
                                className="shrink-0"
                            >
                                {act.when}
                            </Text>
                            <Text variant="small" className="min-w-0">
                                {act.text}
                            </Text>
                        </li>
                    ))
                )}
            </ol>
            {pages && <Pagination pages={pages} />}
        </FormSection>
    );
}

export function CampaignAsset({
    onOpenDialog,
    onNavigate,
    ...initial
}: PageProps) {
    const [props, setProps] = useState(initial);
    const [draft, setDraft] = useState({ dirty: false, frozen: false });
    const [stale, setStale] = useState(false);
    const [review, setReview] = useState(0);
    const requests = useCampaignDialogRequests();
    function applyRead(
        next: TerritoryRead,
        mode: "refresh" | "save" | "review",
    ) {
        if (
            mode === "review" ||
            (mode === "refresh" &&
                !draft.dirty &&
                props.editor?.revision !== next.editor?.revision)
        )
            setReview((value) => value + 1);
        const changed =
            mode === "refresh" &&
            draft.dirty &&
            props.editor?.revision !== next.editor?.revision;
        if (!next.editor && !changed) setDraft({ dirty: false, frozen: false });
        setStale(changed);
        // Keep dirty selections on the quote the player saw. A conflicting
        // read can update income but cannot silently rebase or discard them.
        setProps((current) => ({
            ...current,
            ...next,
            editor:
                changed && current.editor
                    ? {
                          ...current.editor,
                          effects: next.editor?.effects ?? [],
                          otherChoices: next.editor?.otherChoices ?? [],
                      }
                    : next.editor,
        }));
    }
    function applyDetail(detail: unknown) {
        if (
            !detail ||
            typeof detail !== "object" ||
            !("actions" in detail) ||
            !Array.isArray(detail.actions)
        ) {
            setError("Saved. Reload the asset to see the changes.");
            return;
        }
        const next = detail as CampaignAssetProps;
        if (
            next.choiceContext &&
            next.choiceContext.key === props.choiceContext?.key
        ) {
            applyRead(
                { ...next, choiceContext: next.choiceContext },
                "refresh",
            );
        } else {
            setProps(next);
            setStale(false);
            setDraft({ dirty: false, frozen: false });
        }
        document.title = next.title + " | Gyrinx";
    }
    const holding = useHoldingDialog(({ detail }) => applyDetail(detail), {
        onNavigate,
        async refresh() {
            const url = new URL(location.href);
            url.searchParams.set("holding_summary", "1");
            const response = await fetch(url.pathname + url.search, {
                headers: { Accept: "application/json" },
                redirect: "error",
                cache: "no-store",
            });
            if (!response.ok) throw new Error("Could not refresh the asset");
            applyDetail(await response.json());
        },
    });
    const [error, setError] = useState("");
    const locked = draft.frozen || stale;
    const choices = useTerritoryChoices(
        props.choiceContext,
        props.title,
        locked || requests.pending || !!holding.dialog,
        (read) => applyRead(read, "refresh"),
    );
    return (
        <>
            {choices.picker}
            <div hidden={!!choices.picker} data-busy="off">
                <PageFrame
                    className="min-w-0 space-y-8 [overflow-wrap:anywhere]"
                    title={props.title}
                    breadcrumb={
                        <Breadcrumbs
                            items={props.breadcrumbs.map((crumb) => ({
                                label: crumb.label,
                                href: crumb.href,
                            }))}
                        />
                    }
                    actions={
                        <div
                            className="contents"
                            inert={choices.busy || locked}
                        >
                            <AssetActions
                                actions={props.actions}
                                onOpenDialog={onOpenDialog ?? holding.open}
                                onError={setError}
                            />
                        </div>
                    }
                >
                    {holding.dialog}
                    {error && <InlineError>{error}</InlineError>}
                    <Details details={props.details} />
                    {choices.feedback}
                    <CardControlsContext.Provider value={choices.controls}>
                        {props.choiceContext && (
                            <TerritoryBoonChoices
                                key={
                                    props.choiceContext.recoveryKey +
                                    ":" +
                                    review
                                }
                                editor={props.editor}
                                context={props.choiceContext}
                                onStatus={setDraft}
                                onSave={(next) => applyRead(next, "save")}
                                onReview={(next) => applyRead(next, "review")}
                                stale={stale}
                                busy={choices.busy || requests.pending}
                            >
                                {props.editor?.otherChoices.map(
                                    (row, index) => (
                                        <div
                                            key={row.label + index}
                                            className="grid min-w-0 items-center gap-2 py-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] sm:gap-4"
                                        >
                                            <Text as="div" variant="small">
                                                <Text
                                                    as="span"
                                                    variant="emphasis"
                                                >
                                                    {row.label}
                                                </Text>
                                            </Text>
                                            <Stack spacing="compact">
                                                {row.choices.map((choice) => (
                                                    <ChoiceValue
                                                        key={choice.key}
                                                        choice={choice}
                                                        choose={choices.choose}
                                                    />
                                                ))}
                                            </Stack>
                                        </div>
                                    ),
                                )}
                            </TerritoryBoonChoices>
                        )}
                        {!props.editor && props.boons.length > 0 && (
                            <Boons rows={props.boons} choose={choices.choose} />
                        )}
                    </CardControlsContext.Provider>
                    <Battles
                        kind={props.details.kind}
                        battles={props.battles}
                    />
                    <History history={props.history} pages={props.pages} />
                </PageFrame>
            </div>
        </>
    );
}
