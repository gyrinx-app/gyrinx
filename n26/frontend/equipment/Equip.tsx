import {
    useCallback,
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import {
    Text,
    Alert,
    StatusText,
    Breadcrumbs,
    Button,
    ButtonLink,
    CatalogueFrame,
    type CatalogueFilters,
    EquipmentRow,
    equipmentDraft,
    type EquipmentDraft,
    EquipmentRail,
    Icon,
    MenuButton,
    MenuLink,
    Spinner,
    GangFigures,
    UserLink,
    WorkflowLayout,
    ModelHeader,
    EquipmentModel,
    EquipmentBudget,
    QuickSwitcher,
    showSuccessToast,
    type EquipmentPurchase,
} from "../ui";
import { ChoiceHost, useModelPicker } from "../choices/useChoicePicker";
import { useInlineChanges } from "../card-actions/useInlineChanges";
import { Command } from "./Command";
import {
    blankValues,
    equipmentKinds,
    panelDraft,
    type EquipDraft,
    type EquipOutcome,
    type EquipProps,
    type ModelNavigation,
} from "./types";
import { readEquipment, SignInRequired, type Visit } from "./equipmentRead";

type RememberedCatalogue = {
    drafts: Record<string, EquipmentDraft>;
    rows: Set<string>;
    filters?: CatalogueFilters;
};
export type EquipmentMemory = {
    catalogues: Map<string, RememberedCatalogue>;
    addresses: Map<string, string>;
    query: string;
};
const keyFor = (page: EquipProps) => page.recoveryKey + ":" + page.scope;

function sameCard(page: EquipProps, next: EquipProps) {
    return (
        page.model?.card.stored.id === next.model?.card.stored.id &&
        next.requestKey !== page.requestKey
    );
}

export function Equip({
    navigation,
    memory,
    ...initial
}: EquipProps & {
    navigation?: ModelNavigation;
    memory?: EquipmentMemory;
}) {
    const [catalogue] = useState(
        () => memory?.catalogues ?? new Map<string, RememberedCatalogue>(),
    );
    const [saved] = useState(() => catalogue.get(keyFor(initial)));
    const [page, setPage] = useState(initial);
    const [purchaseDrafts, setPurchaseDrafts] = useState<
        Record<string, EquipmentDraft>
    >(saved?.drafts ?? {});
    const [draft, setDraft] = useState<EquipDraft | null>(() =>
        initial.dialog ? panelDraft(initial, initial.dialog) : null,
    );
    const [generation, setGeneration] = useState(0);
    const [expanded, setExpanded] = useState(initial.owned);
    const [openRows, setOpenRows] = useState<Set<string>>(
        () =>
            new Set([
                ...(saved?.rows ?? []),
                ...(initial.owned ? [initial.owned] : []),
            ]),
    );
    const [commandFrozen, setFrozen] = useState(false);
    const [tallyMode, setTallyMode] = useState(false);
    const tallyActive = useRef(false);
    const tallyQueue = useRef<EquipDraft[]>([]);
    const [queueNotice, setQueueNotice] = useState("");
    const [visit, setVisit] = useState<Visit | null>(null);
    const loading = !!visit || !!navigation?.pending;
    const lastSearch = useRef(memory?.query ?? "");
    const [initialFilters, setInitialFilters] = useState<
        CatalogueFilters | undefined
    >(
        () =>
            saved?.filters ??
            (memory?.query && initial.scope !== "stash"
                ? { query: memory.query }
                : undefined),
    );
    const filters = useRef(initialFilters);
    const address = useRef(location.href);
    const focusOnRead = useRef<Visit["mode"] | null>(null);
    const feedback = useRef<HTMLDivElement>(null);
    const [inlinePending, setInlinePending] = useState(false);
    const [busyControl, setBusyControl] = useState<string | null>(null);
    const [failure, setFailure] = useState<{
        visit: Visit;
        signIn: boolean;
    } | null>(null);
    function refreshCard(notice?: string) {
        setBusyControl(null);
        setVisit({ mode: "card", href: address.current, notice });
    }
    const changes = useInlineChanges({
        storage: page.model
            ? page.navigationKey + ":card:" + page.model.card.stored.id
            : "",
        csrfToken: page.csrfToken,
        signInHref: page.signInHref,
        async refreshSession() {
            const next = await readEquipment(
                page,
                new URL(address.current),
                new AbortController().signal,
            );
            if (next.model?.card.stored.id !== page.model?.card.stored.id)
                throw new Error();
            return next.csrfToken;
        },
        begin() {
            if (
                loading ||
                commandFrozen ||
                draft ||
                tallyActive.current ||
                failure?.visit.mode === "card"
            )
                return false;
            setFailure(null);
            return true;
        },
        saved: refreshCard,
        review: refreshCard,
    });
    const frozen =
        commandFrozen ||
        !!changes.job ||
        visit?.mode === "card" ||
        failure?.visit.mode === "card";
    const [section, setSection] = useState(initial.section);
    const root = useRef<HTMLDivElement>(null);
    const trigger = useRef<HTMLElement | null>(null);
    const clicked = useRef<HTMLElement | null>(null);
    const heading = useRef<HTMLHeadingElement>(null);
    const returnFocus = useRef(false);
    const cardButton = useRef<HTMLButtonElement>(null);
    const cardId = page.model?.card.stored.id
        ? `model-${page.model.card.stored.id}`
        : undefined;
    const source = page.scopeTabs.find((tab) => tab.current);
    const [phone] = useState(() => window.matchMedia?.("(width < 48rem)"));
    const [listMenu, setListMenu] = useState(!!phone?.matches);
    useEffect(() => {
        if (!phone) return;
        const change = () => setListMenu(phone.matches);
        phone.addEventListener("change", change);
        return () => phone.removeEventListener("change", change);
    }, [phone]);
    const [smallScreen] = useState(
        () => initial.model && window.matchMedia?.("(width < 64rem)"),
    );
    const [compact, setCompact] = useState(!!smallScreen?.matches);
    const [cardOpen, setCardOpen] = useState(
        () => !!initial.dialog || window.location.hash === `#${cardId}`,
    );
    const canFold = compact && !!cardId && !!page.model?.tabs.length;
    const cardHidden = canFold && !cardOpen;
    const cardLabel = cardOpen ? "Hide card" : "Show card";
    useEffect(() => {
        if (!smallScreen || !cardId) return;
        const resize = () => {
            // Keep the focused control and a dialog's return target reachable.
            const card = document.getElementById(cardId);
            if (
                smallScreen.matches &&
                (tallyActive.current ||
                    card?.contains(document.activeElement) ||
                    ((draft || loading) && card?.contains(trigger.current)))
            ) {
                setCardOpen(true);
            }
            if (
                !smallScreen.matches &&
                document.activeElement === cardButton.current
            ) {
                heading.current?.focus({ preventScroll: true });
            }
            setCompact(smallScreen.matches);
        };
        smallScreen.addEventListener("change", resize);
        return () => smallScreen.removeEventListener("change", resize);
    }, [smallScreen, cardId, draft, loading]);

    const stopTallyQueue = useCallback(() => {
        tallyActive.current = false;
        setTallyMode(false);
        if (tallyQueue.current.length) {
            setQueueNotice(
                `${tallyQueue.current.length} queued counter ${tallyQueue.current.length === 1 ? "change was" : "changes were"} not sent. Resolve the earlier change before adding them again.`,
            );
            tallyQueue.current = [];
        }
    }, []);
    useEffect(() => {
        if (!returnFocus.current) return;
        returnFocus.current = false;
        // The player can fold the card between a failed menu read and Retry.
        if (
            cardHidden &&
            cardId &&
            document.getElementById(cardId)?.contains(trigger.current)
        )
            cardButton.current?.focus();
        else if (trigger.current?.isConnected) trigger.current.focus();
        else heading.current?.focus();
    }, [generation, cardHidden, cardId]);
    function rememberCatalogue() {
        // Payments, profiles and options belong to one fighter and price list.
        catalogue.set(keyFor(page), {
            drafts: purchaseDrafts,
            rows: openRows,
            filters: filters.current,
        });
        if (!memory) return;
        memory.query = lastSearch.current;
        const listing = new URL(page.listingHref, location.href);
        const params = new URL(address.current).searchParams;
        for (const key of ["section", "owned"]) {
            const value = params.get(key);
            if (value) listing.searchParams.set(key, value);
            else listing.searchParams.delete(key);
        }
        memory.addresses.set(listing.pathname, listing.href);
    }
    function updatePage(next: EquipProps) {
        const different = keyFor(page) !== keyFor(next);
        if (different) {
            rememberCatalogue();
            const remembered = catalogue.get(keyFor(next));
            const nextFilters =
                remembered?.filters ??
                (next.scope === "stash"
                    ? undefined
                    : { query: lastSearch.current });
            filters.current = nextFilters;
            setInitialFilters(nextFilters);
            setPurchaseDrafts(remembered?.drafts ?? {});
            setOpenRows(
                new Set([
                    ...(remembered?.rows ?? []),
                    ...(next.owned ? [next.owned] : []),
                ]),
            );
            if (page.recoveryKey !== next.recoveryKey) {
                setCardOpen(
                    !!next.dialog ||
                        location.hash ===
                            "#model-" + next.model?.card.stored.id,
                );
            }
            setQueueNotice("");
        }
        setPage(next);
        setSection(next.section);
    }
    const applyRead = useEffectEvent((next: EquipProps, visit: Visit) => {
        updatePage(next);
        if (visit.mode === "card") {
            focusOnRead.current = "card";
            if (visit.notice) showSuccessToast(visit.notice);
        }
        if (visit.mode !== "panel" && visit.mode !== "card") {
            setExpanded(next.owned);
            if (next.owned)
                setOpenRows((previous) => new Set([...previous, next.owned]));
            trigger.current = null;
            focusOnRead.current = visit.mode;
        }
        setDraft(next.dialog ? panelDraft(next, next.dialog) : null);
        setGeneration((value) => value + 1);
        const state = { ...history.state, htmx: false };
        const target = new URL(visit.href, location.href);
        // An unavailable list can fall back to a different catalogue.
        if (
            target.searchParams.has("list") &&
            target.searchParams.get("list") !== next.scope
        ) {
            if (next.scope) target.searchParams.set("list", next.scope);
            else target.searchParams.delete("list");
        }
        if (
            visit.mode === "panel" ||
            visit.mode === "history" ||
            visit.mode === "card"
        )
            history.replaceState(state, "", target);
        else history.pushState(state, "", target);
        window.dispatchEvent(new Event("n26:location-changed"));
        document.title = next.model
            ? `Equip ${next.model.name} | Gyrinx`
            : "Equip | Gyrinx";
        address.current = location.href;
        setFailure(null);
        setVisit(null);
    });
    useEffect(() => {
        if (!visit) return;
        const controller = new AbortController();
        const target = new URL(visit.href, location.href);
        void readEquipment(page, target, controller.signal)
            .then((next) => {
                if (visit.mode === "card" && !sameCard(page, next))
                    throw new Error();
                if (!controller.signal.aborted) applyRead(next, visit);
            })
            .catch((error) => {
                if (controller.signal.aborted) return;
                // A failed Back must not leave the previous fighter's controls
                // active under a different fighter's URL.
                if (visit.mode === "history")
                    history.replaceState(
                        { ...history.state, htmx: false },
                        "",
                        address.current,
                    );
                setFailure({ visit, signIn: error instanceof SignInRequired });
                setVisit(null);
            });
        return () => controller.abort();
    }, [visit, page]);
    useLayoutEffect(() => {
        if (visit) return;
        if (failure) {
            feedback.current?.focus();
            return;
        }
        const mode = focusOnRead.current;
        if (!mode) return;
        focusOnRead.current = null;
        if (page.dialog) return;
        if (mode === "list")
            root.current
                ?.querySelector<HTMLElement>(
                    "[data-equip-lists] :is(button, [aria-current=page])",
                )
                ?.focus();
        else {
            heading.current?.focus({ preventScroll: true });
            if (mode === "fighter" && (window.scrollX || window.scrollY))
                window.scrollTo(0, 0);
        }
    }, [visit, page, failure]);
    function openScreen(href: string, previous?: string) {
        if (
            !navigation ||
            frozen ||
            tallyActive.current ||
            draft ||
            (!previous && loading)
        )
            return;
        setVisit(null);
        setFailure(null);
        rememberCatalogue();
        navigation.open(href, previous);
    }
    const screen = {
        page,
        href: page.listingHref,
        title: "Equip " + page.model?.name,
        tabs: navigation && page.model ? page.model.tabs : [],
        blocked: () =>
            frozen || loading || tallyActive.current || !!draft || !!failure,
        async refresh(signal: AbortSignal) {
            const next = await readEquipment(
                page,
                new URL(location.href),
                signal,
            );
            if (signal.aborted) return;
            if (!sameCard(page, next)) throw new Error();
            updatePage(next);
            if (next.model)
                document.title = `Equip ${next.model.name} | Gyrinx`;
        },
        openScreen,
    };
    const picker = useModelPicker(screen);
    useLayoutEffect(() => {
        if (!loading && !picker.showing) address.current = location.href;
    }, [
        loading,
        picker.showing,
        page,
        generation,
        section,
        expanded,
        frozen,
        tallyMode,
    ]);
    const restore = useEffectEvent(() => {
        if (navigation?.dialogs.handleHistory(screen) || picker.handleHistory())
            return;
        const anotherTab = /\/(edit|options)\/$/.test(location.pathname);
        if (frozen || tallyActive.current || (draft && anotherTab)) {
            history.pushState(
                { ...history.state, htmx: false },
                "",
                address.current,
            );
            return;
        }
        if (navigation && (anotherTab || navigation.pending)) {
            openScreen(location.href, address.current);
            return;
        }
        if (
            location.href.split("#")[0] === address.current.split("#")[0] &&
            !visit
        )
            return;
        setBusyControl(null);
        setVisit({ href: location.href, mode: "history" });
    });
    useEffect(() => {
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, []);
    function navigate(
        href: string,
        mode: Visit["mode"],
        control: string | null = null,
    ) {
        if (loading || frozen || tallyActive.current || draft) return;
        const target = new URL(href, location.href);
        if (target.origin !== location.origin) return;
        address.current = location.href;
        setBusyControl(control);
        setVisit({ mode, href: target.href });
    }
    function open(event: MouseEvent<HTMLDivElement>) {
        if (page.model) navigation?.dialogs.open(event, page.model, screen);
        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        const anchor = (event.target as Element).closest<HTMLAnchorElement>(
            "a[href]",
        );
        if (!anchor || anchor.target || anchor.hasAttribute("download")) return;
        const url = new URL(anchor.href, window.location.href);
        const lists = anchor.closest("[data-equip-lists]");
        if (lists && url.origin === location.origin) {
            event.preventDefault();
            if (source && url.href === new URL(source.href, location.href).href)
                lists.querySelector("button")?.focus();
            else navigate(url.href, "list");
            return;
        }

        if (
            url.origin !== window.location.origin ||
            url.pathname !==
                new URL(page.action, window.location.href).pathname ||
            !equipmentKinds.some((kind) => url.searchParams.has(kind))
        )
            return;
        event.preventDefault();
        if (frozen || tallyActive.current || loading) return;
        const current = new URLSearchParams(window.location.search);
        for (const [name, value] of [
            ["section", current.get("section") || ""],
            ["owned", expanded],
        ]) {
            if (value) url.searchParams.set(name, value);
            else url.searchParams.delete(name);
        }
        const menu = anchor.closest('[role="menu"]');
        trigger.current =
            menu?.parentElement?.querySelector<HTMLButtonElement>(
                'button[aria-haspopup="menu"]',
            ) || anchor;
        navigate(url.href, "panel", trigger.current.dataset.busyId || null);
    }
    function navigationValues() {
        const params = new URLSearchParams(window.location.search);
        return {
            ...blankValues(page),
            section: params.get("section") || "",
            owned: expanded,
            request_key: crypto.randomUUID(),
        };
    }
    function buy(
        purchase: EquipmentPurchase,
        paid: string,
        selection: string[],
        parts: Array<{ key: string; paid: string }>,
    ) {
        if (frozen || tallyActive.current || loading) return;
        trigger.current =
            clicked.current || (document.activeElement as HTMLElement);
        setBusyControl(trigger.current?.dataset.busyId || null);
        const surcharge = purchase.choices
            .flatMap((group) => group.options)
            .filter((option) => selection.includes(option.key))
            .reduce((sum, option) => sum + option.surcharge, 0);
        const payment =
            paid.trim() === "" ? "" : String(Number(paid) + surcharge);
        setDraft({
            auto: true,
            question: null,
            dialog: null,
            values: {
                ...navigationValues(),
                action: "buy",
                thing: purchase.key,
                display_name: purchase.name,
                display_details: JSON.stringify([
                    ...purchase.choices
                        .flatMap((group) => group.options)
                        .filter((option) => selection.includes(option.key))
                        .map((option) => option.name),
                    ...parts.map(
                        (part) =>
                            `${purchase.parts.find((option) => option.key === part.key)?.name || "Weapon profile"}: ${part.paid || "quoted price"}${part.paid ? "¢" : ""}`,
                    ),
                ]),
                paid: payment,
                selection: JSON.stringify(selection),
                parts: JSON.stringify(parts),
            },
        });
        setGeneration((value) => value + 1);
    }
    function settled(outcome: EquipOutcome) {
        updatePage(outcome.page);
        if (tallyActive.current && tallyQueue.current.length) {
            setDraft(tallyQueue.current.shift()!);
            setGeneration((value) => value + 1);
            return;
        }
        tallyActive.current = false;
        setTallyMode(false);
        setFrozen(false);
        setFailure(null);
        if (outcome.confirmation) {
            const question = outcome.confirmation;
            const values = {
                ...navigationValues(),
                ...Object.fromEntries(
                    question.carry.filter(([name]) => name !== "recovery_key"),
                ),
                confirmed: question.confirm_value,
                rate: question.checkbox
                    ? question.checkbox.checked
                        ? question.checkbox.value
                        : ""
                    : new URLSearchParams(question.carry).get("rate") || "",
            };
            setDraft({ auto: false, dialog: null, question, values });
        } else {
            setDraft(null);
            window.history.replaceState(
                window.history.state,
                "",
                outcome.page.listingHref,
            );
            returnFocus.current = true;
        }
        setGeneration((value) => value + 1);
    }
    function dismiss() {
        if (frozen) return;
        returnFocus.current = true;
        setDraft(null);
        setGeneration((value) => value + 1);
        window.history.replaceState(window.history.state, "", page.listingHref);
    }
    const command = (
        <Command
            key={generation}
            page={page}
            draft={draft}
            onSettled={settled}
            onPage={updatePage}
            onDismiss={dismiss}
            onFrozen={setFrozen}
            onInlinePending={setInlinePending}
            onQueueBlocked={stopTallyQueue}
            queueNotice={queueNotice}
        />
    );
    const Layout = page.model ? ModelHeader : WorkflowLayout;
    const workspace = (
        <div
            className={
                page.model
                    ? "grid min-w-0 grid-cols-1 items-start gap-3 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] xl:gap-6 xl:[&>.n26-model-overview]:grid-cols-1"
                    : undefined
            }
        >
            {page.model && (
                <EquipmentModel
                    model={page.model}
                    cardHidden={cardHidden}
                    csrfToken={page.csrfToken}
                    frozen={frozen || loading}
                    countersFrozen={loading || (frozen && !tallyMode)}
                    pendingTally={
                        tallyMode && inlinePending
                            ? draft?.values.assignment
                            : undefined
                    }
                    pendingChoice={changes.job?.href}
                    onChoiceVisibility={changes.dismiss}
                    onTally={(assignment, change, name) => {
                        if ((frozen && !tallyActive.current) || loading) return;
                        trigger.current = document.activeElement as HTMLElement;
                        const step: EquipDraft = {
                            auto: true,
                            question: null,
                            dialog: null,
                            values: {
                                ...navigationValues(),
                                action: "tally",
                                assignment,
                                change: String(change),
                                display_name: name,
                                display_details: JSON.stringify([
                                    `Recorded counter change: ${change > 0 ? "+" : ""}${change}.`,
                                ]),
                            },
                        };
                        if (tallyActive.current) {
                            tallyQueue.current.push(step);
                            return;
                        }
                        tallyActive.current = true;
                        setTallyMode(true);
                        setQueueNotice("");
                        setDraft(step);
                        setGeneration((value) => value + 1);
                    }}
                />
            )}
            <div className="flex min-w-0 flex-col gap-3">
                {navigation?.feedback(
                    loading || frozen || tallyMode || !!draft,
                    openScreen,
                    page.signInHref,
                )}
                {page.messages.map((message, index) => (
                    <Alert key={`${generation}:${index}`} tone={message.tone}>
                        {message.text}
                    </Alert>
                ))}
                {queueNotice && !draft && (
                    <Alert tone="warning">{queueNotice}</Alert>
                )}
                {failure && (
                    <Alert
                        tone="error"
                        dismissible={false}
                        ref={feedback}
                        tabIndex={-1}
                    >
                        {failure.visit.notice && failure.visit.notice + " "}
                        {failure.signIn
                            ? "Sign in again to view this equipment."
                            : "The equipment details could not be loaded. Try again."}{" "}
                        <Button
                            size="sm"
                            disabled={loading}
                            onClick={(event) => {
                                if (failure.visit.mode === "card")
                                    setVisit(failure.visit);
                                else
                                    navigate(
                                        failure.visit.href,
                                        failure.visit.mode,
                                        event.currentTarget.dataset.busyId ||
                                            null,
                                    );
                            }}
                        >
                            {failure.visit.mode === "card"
                                ? "Retry load"
                                : "Try again"}
                        </Button>{" "}
                        {failure.signIn && (
                            <ButtonLink
                                href={page.signInHref}
                                size="sm"
                                target="_blank"
                                rel="noopener"
                            >
                                Sign in
                            </ButtonLink>
                        )}
                    </Alert>
                )}
                <StatusText as="span" variant="inherit" className="sr-only">
                    {loading ? "Loading equipment details…" : ""}
                </StatusText>
                <div className="grid min-w-0 grid-cols-1 gap-x-4 gap-y-2 md:grid-cols-[10rem_minmax(0,1fr)]">
                    <aside className="flex w-full min-w-0 flex-wrap items-center justify-between gap-x-2 gap-y-1 self-start md:sticky md:top-[calc(var(--n26-sticky-top,3.5rem)+0.75rem)] md:z-10 md:max-h-[calc(100dvh-var(--n26-sticky-top,3.5rem)-1.5rem)] md:flex-col md:items-stretch md:gap-3 md:overflow-y-auto md:overscroll-contain md:has-[[aria-expanded=true]]:z-50 md:has-[[aria-expanded=true]]:overflow-visible">
                        {listMenu && source ? (
                            <nav
                                aria-label="Which list"
                                data-equip-lists=""
                                className="min-w-0 max-w-full [&>div]:max-w-full [&_button]:max-w-full"
                            >
                                <MenuButton
                                    label={`${source.label}, change equipment list`}
                                    title={source.title}
                                    align="start"
                                    disabled={
                                        frozen ||
                                        loading ||
                                        tallyMode ||
                                        !!draft
                                    }
                                    trigger={
                                        <>
                                            <span className="min-w-0 text-left whitespace-normal wrap-anywhere">
                                                {source.label}
                                            </span>
                                            {visit?.mode === "list" ? (
                                                <Spinner label="Loading equipment list" />
                                            ) : (
                                                <Icon name="chevron-down" />
                                            )}
                                        </>
                                    }
                                >
                                    {page.scopeTabs.map((tab) => (
                                        <MenuLink key={tab.key} href={tab.href}>
                                            <span
                                                title={tab.title}
                                                className="flex items-center justify-between gap-2 wrap-anywhere"
                                            >
                                                {tab.label}
                                                {tab.current && (
                                                    <Icon
                                                        name="check"
                                                        label="Current list"
                                                    />
                                                )}
                                            </span>
                                        </MenuLink>
                                    ))}
                                </MenuButton>
                            </nav>
                        ) : (
                            <EquipmentRail
                                tabs={page.scopeTabs}
                                disabled={
                                    frozen || loading || tallyMode || !!draft
                                }
                                pending={
                                    visit?.mode === "list"
                                        ? visit.href
                                        : undefined
                                }
                                onFollow={(href) => navigate(href, "list")}
                            />
                        )}
                        {page.model && (
                            <EquipmentBudget
                                model={page.model}
                                tradePointsHref={page.tradePointsHref}
                            />
                        )}
                        {page.scope === "all" && (
                            <div className="w-full min-w-0 rounded-box border border-box-border p-3">
                                <Text variant="small-label">
                                    Every item in the library
                                </Text>
                                <Text variant="caption" className="mt-0.5">
                                    Includes equipment outside the gang's lists.
                                    Equipment on those lists uses their prices.
                                    Other equipment uses the Trading Post price,
                                    or its standard price if it is absent from
                                    the Trading Post.
                                </Text>
                            </div>
                        )}
                        {page.postIsShut && page.tradePointsHref && (
                            <div className="w-full min-w-0 rounded-box border border-box-border p-3">
                                <Text variant="small-label">
                                    Not tracking trade points
                                </Text>
                                <Text variant="caption" className="mt-0.5">
                                    Start a Trading Post visit to track trade
                                    points.
                                </Text>
                                {page.foundingBlocksVisit ? (
                                    <>
                                        <Button
                                            size="xs"
                                            disabled
                                            aria-describedby="equip-visit-reason"
                                            className="w-full min-w-0 whitespace-normal! text-left"
                                        >
                                            Set up Trading Post visit →
                                        </Button>
                                        <Text
                                            variant="caption"
                                            id="equip-visit-reason"
                                            className="mt-1"
                                        >
                                            Complete Spend founding TP first.
                                            You can have only one of these
                                            actions open at a time.
                                        </Text>
                                    </>
                                ) : (
                                    <ButtonLink
                                        href={page.tradePointsHref}
                                        size="xs"
                                        variant="primary"
                                        className="w-full min-w-0 whitespace-normal! text-left"
                                    >
                                        Set up Trading Post visit →
                                    </ButtonLink>
                                )}
                            </div>
                        )}
                        {!page.postIsShut &&
                            !page.visitingTradingPost &&
                            !page.model?.budget &&
                            page.tradePointsHref && (
                                <ButtonLink
                                    href={page.tradePointsHref}
                                    size="sm"
                                    variant="text"
                                    className="min-w-0 whitespace-normal! text-left"
                                >
                                    Track trade points →
                                </ButtonLink>
                            )}
                    </aside>
                    <CatalogueFrame
                        {...page}
                        key={keyFor(page)}
                        scopeLabel="equipment"
                        section={section}
                        onSectionChange={setSection}
                        initialFilters={initialFilters}
                        onFiltersChange={(view) => {
                            filters.current = view;
                            if (page.scope !== "stash")
                                lastSearch.current = view.query;
                        }}
                        noun="item"
                        plural="items"
                        sectionLabel="Equipment sections"
                        filters={page.scope !== "stash"}
                        categoriesOpen={!page.model}
                        listedPrice={({ purchase, key }) =>
                            purchase &&
                            !purchase.tradePoints &&
                            !purchase.exclusive &&
                            !purchase.choices.length &&
                            !purchase.parts.length &&
                            (purchaseDrafts[key]?.paid ??
                                String(purchase.price)) ===
                                String(purchase.price)
                                ? purchase.price
                                : undefined
                        }
                        empty={
                            page.scope === "stash"
                                ? "Nothing in the stash yet."
                                : page.model
                                  ? "No equipment lists yet. Choose Unrestricted to browse the library."
                                  : "No equipment lists yet. Choose Unrestricted to browse the library, or In stash to manage what the gang holds."
                        }
                        renderEntry={(entry) => (
                            <EquipmentRow
                                entry={entry}
                                expanded={openRows.has(entry.key)}
                                disabled={frozen || loading}
                                onExpand={() => {
                                    if (loading) return;
                                    const opening = !openRows.has(entry.key);
                                    setOpenRows((previous) => {
                                        const next = new Set(previous);
                                        if (opening) next.add(entry.key);
                                        else next.delete(entry.key);
                                        return next;
                                    });
                                    const next = opening
                                        ? entry.key
                                        : expanded === entry.key
                                          ? ""
                                          : expanded;
                                    setExpanded(next);
                                    const url = new URL(window.location.href);
                                    if (next)
                                        url.searchParams.set("owned", next);
                                    else url.searchParams.delete("owned");
                                    window.history.replaceState(
                                        window.history.state,
                                        "",
                                        url,
                                    );
                                }}
                                draft={
                                    purchaseDrafts[entry.key] ??
                                    equipmentDraft(entry)
                                }
                                onDraftChange={(update) =>
                                    setPurchaseDrafts((previous) => ({
                                        ...previous,
                                        [entry.key]: update(
                                            previous[entry.key] ??
                                                equipmentDraft(entry),
                                        ),
                                    }))
                                }
                                ownedLabel={
                                    page.model ? "equipped" : "in stash"
                                }
                                onBuy={buy}
                            />
                        )}
                    />
                </div>
            </div>
        </div>
    );
    const content = (
        <div
            ref={root}
            inert={visit?.mode === "history"}
            onClick={open}
            onClickCapture={(event) => {
                clicked.current = (
                    event.target as Element
                ).closest<HTMLElement>("button, a[href]");
                if (
                    (frozen || tallyActive.current) &&
                    (event.target as Element).closest(
                        'a[href]:not([target="_blank"])',
                    )
                )
                    event.preventDefault();
            }}
            onSubmitCapture={(event) => {
                if (
                    (frozen || tallyActive.current) &&
                    !(event.target as Element).closest(
                        "dialog, [data-equip-command]",
                    )
                )
                    event.preventDefault();
            }}
        >
            <Layout
                tabs={
                    page.model && navigation
                        ? navigation.tabs(page.model.tabs, openScreen)
                        : page.model?.tabs
                }
                tabActions={
                    canFold &&
                    page.model && (
                        <Button
                            ref={cardButton}
                            size="sm"
                            aria-controls={cardId}
                            aria-expanded={cardOpen}
                            aria-label={`${cardLabel} for ${page.model.name}`}
                            disabled={loading || frozen || tallyMode}
                            onClick={() => setCardOpen(!cardOpen)}
                        >
                            {cardLabel}
                        </Button>
                    )
                }
                title={page.model?.name || "Equip"}
                trailing={
                    page.model ? (
                        <QuickSwitcher
                            key={page.recoveryKey}
                            {...page.model.switcher}
                            onFollow={(href) => navigate(href, "fighter")}
                            busy={visit?.mode === "fighter"}
                            disabled={loading || frozen || tallyMode || !!draft}
                        />
                    ) : undefined
                }
                headingRef={heading}
                lead={
                    page.model?.role ||
                    (page.model
                        ? undefined
                        : "Buy equipment for the stash, manage it here or move it to a model.")
                }
                breadcrumb={
                    <Breadcrumbs
                        items={[
                            { label: <UserLink {...page.owner} /> },
                            { label: page.gangName, href: page.gangHref },
                            { label: page.model?.name || "Equip" },
                        ]}
                    />
                }
                actions={<GangFigures data={page.figures} />}
                footer={null}
            >
                {workspace}
            </Layout>
            {command}
        </div>
    );
    return (
        <ChoiceHost
            choices={picker}
            busyControl={
                navigation?.dialogs.control ??
                (loading || (inlinePending && !tallyMode) ? busyControl : null)
            }
        >
            {content}
            {changes.dialog}
        </ChoiceHost>
    );
}
