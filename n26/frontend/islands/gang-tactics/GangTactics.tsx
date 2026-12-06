import { TacticNotes } from "./TacticNotes";
import { TacticCard, type Card as TacticCardData } from "./TacticCard";
import { useCarouselGestures } from "./useCarouselGestures";
import { postForm } from "../../http/command";
import { PrintPreview } from "./PrintPreview";
import {
    useEffect,
    useRef,
    useState,
    type CSSProperties,
    type FormEvent,
} from "react";
import {
    Button,
    Dialog,
    FormActions,
    ButtonLink,
    RadioCards,
    RadioCard,
    Field,
    FieldErrors,
    Input,
    Icon,
    MenuButton,
    MenuAction,
    SelectionLinks,
    Checkbox,
    Card,
    SectionHeading,
    Text,
    InlineError,
    StatusText,
    NativeSelect,
} from "../../ui";

export type GangTacticsProps = {
    cards: TacticCardData[];
    yours: boolean;
    revision: string;
    toGenerate: number;
    tableChoices: {
        value: string;
        label: string;
        description: string;
        checked: boolean;
        full: boolean;
    }[];
    count: string;
    errors: Record<string, string[]>;
    csrfToken: string;
    rollUrl: string;
    batchUrl: string;
    notesUrl: string;
    notesActor: string;
    /** Every set in the library: a bonus card may come from any of them. */
    bonusChoices: GangTacticsProps["tableChoices"];
    bonusUrl: string;
    printView: boolean;
    initialCard?: string;
    initialLayout: string;
};
const MIN_COLUMNS = 3;
const MAX_COLUMNS = 7;

export function GangTactics(props: GangTacticsProps) {
    const { yours, printView } = props;
    const [revision, setRevision] = useState(props.revision);
    const [cards, setCards] = useState(props.cards);
    const [editing, setEditing] = useState<TacticCardData | null>(null);
    const [toGenerate, setToGenerate] = useState(props.toGenerate);
    const [tableChoices, setTableChoices] = useState(props.tableChoices);
    const [bonusChoices, setBonusChoices] = useState(props.bonusChoices);
    const [bonusOpen, setBonusOpen] = useState(false);
    const [bonusTable, setBonusTable] = useState("");
    const [bonusCount, setBonusCount] = useState("1");
    const [action, setAction] = useState<{
        kind: "delete" | "reroll";
        keys: string[];
        returnFocusId: string;
    } | null>(null);
    const [actionTable, setActionTable] = useState("");
    const [rollError, setRollError] = useState("");
    const [error, setError] = useState("");

    const submitting = useRef(false);
    const [selected, setSelected] = useState<Set<string>>(new Set());
    const [layout, setLayout] = useState(() =>
        props.initialLayout === "grid" || props.initialLayout === "carousel"
            ? props.initialLayout
            : matchMedia("(max-width: 639px)").matches
              ? "carousel"
              : "grid",
    );
    const orderedCards = printView ? cards : [...cards].reverse();
    const [active, setActive] = useState(() =>
        Math.max(
            0,
            orderedCards.findIndex((card) => card.pk === props.initialCard),
        ),
    );
    const [columns, setColumns] = useState(5);
    const [screenScale, setScreenScale] = useState(1);
    const [lastStart, setLastStart] = useState(Math.max(0, cards.length - 1));
    const [orientation, setOrientation] = useState("portrait");
    const [scaleInput, setScaleInput] = useState("100");
    const scale = Math.min(200, Math.max(25, Number(scaleInput) || 100));
    const activeIndex = useRef(active);
    activeIndex.current = active;
    const track = useRef<HTMLUListElement>(null);
    useEffect(() => {
        if (props.initialCard && layout === "grid" && !printView)
            document
                .getElementById(`tactic-${props.initialCard}`)
                ?.scrollIntoView({ block: "nearest" });
    }, [props.initialCard, layout, printView]);
    const dragging = useCarouselGestures(
        track,
        layout === "carousel" && !printView,
    );
    const [pending, setPending] = useState(false);
    const [table, setTable] = useState(
        tableChoices.find((choice) => choice.checked)?.value ??
            tableChoices.find((choice) => !choice.full)?.value ??
            "",
    );
    useEffect(() => {
        const onPop = () => {
            const value = new URL(location.href).searchParams.get("layout");
            setLayout(
                value === "grid" || value === "carousel"
                    ? value
                    : matchMedia("(max-width: 639px)").matches
                      ? "carousel"
                      : "grid",
            );
        };
        const media = matchMedia("(max-width: 639px)");
        media.addEventListener("change", onPop);
        window.addEventListener("popstate", onPop);
        return () => {
            media.removeEventListener("change", onPop);
            window.removeEventListener("popstate", onPop);
        };
    }, []);
    function chooseLayout(value: string) {
        setLayout(value);
        const url = new URL(location.href);
        url.searchParams.set("layout", value);
        history.pushState({}, "", url);
    }
    function show(index: number) {
        const el = track.current;
        index = Math.max(0, Math.min(lastStart, index));
        const item = el?.children[index] as HTMLElement | undefined;
        if (!el || !item) return;
        setActive(index);
        el.scrollTo({
            left: item.offsetLeft - (el.children[0] as HTMLElement).offsetLeft,
            behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
                ? "instant"
                : "smooth",
        });
    }
    useEffect(() => {
        const el = track.current;
        if (!el || printView) return;
        const first = el.children[0] as HTMLElement | undefined;
        const measure = () => {
            const style = getComputedStyle(el);
            const padding =
                parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
            setScreenScale(
                Math.max(
                    0.1,
                    (el.clientWidth - padding - (columns - 1) * 16) /
                        columns /
                        245,
                ),
            );
            if (layout !== "carousel") return;
            const step = first ? first.offsetWidth + parseFloat(style.gap) : 1;
            const max = Math.max(0, el.scrollWidth - el.clientWidth);
            const last = Math.max(0, Math.ceil((max - 1) / step));
            const index = Math.min(activeIndex.current, last);
            setLastStart(last);
            setActive(index);
            el.scrollLeft = Math.min(index * step, max);
        };
        const observer = new ResizeObserver(measure);
        observer.observe(el);
        if (first) observer.observe(first);
        return () => observer.disconnect();
    }, [columns, layout, printView, cards]);
    function printSelected() {
        const url = new URL(props.rollUrl, location.origin);
        url.searchParams.set("print", "1");
        selected.forEach((pk) => url.searchParams.append("selected", pk));
        window.open(url.toString(), "_blank", "noopener");
    }
    function openAction(kind: "delete" | "reroll", keys: string[]) {
        if (!keys.length || pending) return;
        const origin = document.activeElement as HTMLElement | null;
        const menu = origin?.closest('[role="menu"]');
        setAction({
            kind,
            keys,
            returnFocusId:
                menu?.getAttribute("aria-labelledby") ||
                origin?.id ||
                "tactics-print-action",
        });
        // Start on the first card's own set, unless the gang already holds
        // every tactic in it: then the first set that can still be rolled.
        const own = cards.find((card) => card.pk === keys[0])?.tableKey ?? "";
        const open = rerollChoices(keys).filter((choice) => !choice.full);
        setActionTable(
            open.some((choice) => choice.value === own)
                ? own
                : (open[0]?.value ?? ""),
        );
        setError("");
    }
    // Bonus cards alone may be re-rolled onto any set; a selection with a
    // counted card keeps to the gang's own sets.
    function rerollChoices(keys: string[]) {
        const chosen = cards.filter((card) => keys.includes(card.pk));
        return chosen.length > 0 && chosen.every((card) => card.bonus)
            ? bonusChoices
            : tableChoices;
    }
    function openBonus() {
        if (pending) return;
        setBonusTable(bonusChoices.find((choice) => !choice.full)?.value ?? "");
        setBonusCount("1");
        setError("");
        setBonusOpen(true);
    }
    function changeSelected(kind: "delete" | "reroll") {
        openAction(kind, [...selected]);
    }

    function submitRoll(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const submitter = (event.nativeEvent as SubmitEvent).submitter;
        const how =
            submitter instanceof HTMLButtonElement ? submitter.value : "some";
        void updateCollection(
            props.rollUrl,
            new URLSearchParams({
                table,
                how,
                count: String(form.get("count") ?? ""),
                revision,
            }),
        );
    }

    function submitChange() {
        if (!bonusOpen && !action) return;
        const fields = new URLSearchParams({ revision });
        if (action) {
            fields.set("action", action.kind);
            fields.set("confirmed", "yes");
            for (const key of action.keys) fields.append("selected", key);
            if (action.kind === "reroll") fields.set("table", actionTable);
        } else {
            fields.set("table", bonusTable);
            fields.set("count", bonusCount);
        }

        return updateCollection(
            action ? props.batchUrl : props.bonusUrl,
            fields,
        );
    }

    async function updateCollection(url: string, fields: URLSearchParams) {
        if (submitting.current) return;
        submitting.current = true;
        setPending(true);
        setRollError("");
        setError("");
        try {
            const { status, data } = await postForm(
                url,
                fields,
                props.csrfToken,
            );
            if (status !== 200)
                throw new Error(
                    typeof data.error === "string"
                        ? data.error
                        : "The cards could not be updated.",
                );
            const result = data as Pick<
                GangTacticsProps,
                | "cards"
                | "tableChoices"
                | "bonusChoices"
                | "toGenerate"
                | "revision"
            > & { message: string };
            setCards(result.cards);
            setToGenerate(result.toGenerate);
            setRevision(result.revision);
            setTableChoices(result.tableChoices);
            setBonusChoices(result.bonusChoices);
            setTable(
                result.tableChoices.find(
                    (choice) => choice.value === table && !choice.full,
                )?.value ??
                    result.tableChoices.find((choice) => choice.checked)
                        ?.value ??
                    "",
            );
            const held = new Set(result.cards.map((card) => card.pk));
            setSelected(
                (current) =>
                    new Set([...current].filter((key) => held.has(key))),
            );
            window.dispatchEvent(
                new CustomEvent("toast", {
                    detail: { message: result.message, variant: "success" },
                }),
            );
            setAction(null);
            setBonusOpen(false);
            requestAnimationFrame(() => {
                const target =
                    document.getElementById(
                        bonusOpen
                            ? "tactics-bonus-action"
                            : "tactics-print-action",
                    ) ?? document.getElementById("tactics-bonus-action");
                target?.focus();
            });
        } catch (failure) {
            const reportError = url === props.rollUrl ? setRollError : setError;
            reportError(
                failure instanceof Error
                    ? failure.message
                    : "Reload the collection to check your cards.",
            );
        } finally {
            submitting.current = false;
            setPending(false);
        }
    }
    function toggleCard(key: string) {
        setSelected((current) => {
            const next = new Set(current);
            if (next.has(key)) next.delete(key);
            else next.add(key);
            return next;
        });
    }
    const selectAll = () => setSelected(new Set(cards.map((card) => card.pk)));
    const selectNone = () => setSelected(new Set());
    const cardItems = orderedCards.map((card) => {
        const notesAction = yours
            ? card.notes
                ? "Edit notes"
                : "Add notes"
            : "Suggested summary";
        const notesLabel = `${notesAction} for ${card.name}`;
        return (
            <li key={card.pk} className="n26-tactic-item n26-print-tactic-item">
                {!printView && (
                    <div className="n26-tactic-actions">
                        <label className="n26-tactic-select">
                            <Checkbox
                                aria-label={`Select ${card.name}`}
                                checked={selected.has(card.pk)}
                                onChange={() => toggleCard(card.pk)}
                            />
                            <span className="sr-only">Select {card.name}</span>
                        </label>
                        {(yours || card.timing || card.effect) && (
                            <Button
                                size="xs"
                                id={`notes-${card.pk}`}
                                disabled={pending}
                                onClick={() => setEditing(card)}
                                aria-label={notesLabel}
                                title={notesLabel}
                            >
                                {yours ? <Icon name="pencil" /> : notesAction}
                            </Button>
                        )}
                    </div>
                )}
                <TacticCard
                    card={card}
                    selected={selected.has(card.pk)}
                    printView={printView}
                    onToggle={() => toggleCard(card.pk)}
                />
            </li>
        );
    });
    const gallery = (
        <>
            {!printView && layout === "carousel" && cards.length > 0 && (
                <nav
                    className="n26-tactic-indicators"
                    aria-label="Choose a card"
                >
                    {orderedCards.slice(0, lastStart + 1).map((card, index) => (
                        <Button
                            variant="ghost"
                            size="xs"
                            key={card.pk}
                            type="button"
                            aria-label={`Show card ${index + 1}: ${card.name}`}
                            aria-current={active === index ? "true" : undefined}
                            onClick={() => show(index)}
                        />
                    ))}
                </nav>
            )}
            <div
                className={`n26-tactic-frame ${!printView && layout === "carousel" ? "n26-tactic-carousel" : ""}`}
            >
                {!printView && layout === "carousel" && cards.length > 0 && (
                    <Button
                        className="n26-tactic-previous"
                        aria-label="Previous card"
                        disabled={active === 0}
                        onClick={() => show(active - 1)}
                    >
                        <Icon name="chevron-left" strokeWidth={1.7} />
                    </Button>
                )}
                {printView ? (
                    <PrintPreview
                        orientation={orientation}
                        scale={scale}
                        items={cardItems}
                    />
                ) : (
                    <>
                        <ul
                            ref={track}
                            className="n26-tactic-grid n26-print-tactic-grid"
                            data-dragging={dragging || undefined}
                            onKeyDown={(event) => {
                                if (
                                    layout !== "carousel" ||
                                    (event.target as HTMLElement).closest(
                                        "input, a, button",
                                    )
                                )
                                    return;
                                if (event.key === "ArrowRight") {
                                    event.preventDefault();
                                    show(Math.min(lastStart, active + 1));
                                }
                                if (event.key === "ArrowLeft") {
                                    event.preventDefault();
                                    show(Math.max(0, active - 1));
                                }
                            }}
                            tabIndex={layout === "carousel" ? 0 : undefined}
                            onScroll={() => {
                                const el = track.current;
                                if (
                                    layout !== "carousel" ||
                                    !el?.children.length
                                )
                                    return;
                                const first = el.children[0] as HTMLElement;
                                const step =
                                    first.offsetWidth +
                                    parseFloat(getComputedStyle(el).gap);
                                setActive(
                                    Math.max(
                                        0,
                                        Math.min(
                                            lastStart,
                                            el.scrollLeft >=
                                                el.scrollWidth -
                                                    el.clientWidth -
                                                    1
                                                ? lastStart
                                                : Math.round(
                                                      el.scrollLeft / step,
                                                  ),
                                        ),
                                    ),
                                );
                            }}
                        >
                            {cardItems}
                        </ul>
                    </>
                )}

                {!printView && layout === "carousel" && cards.length > 0 && (
                    <Button
                        className="n26-tactic-next"
                        aria-label="Next card"
                        disabled={active === lastStart}
                        onClick={() => show(active + 1)}
                    >
                        <Icon name="chevron-right" strokeWidth={1.7} />
                    </Button>
                )}
            </div>
            {!cards.length && (
                <Text variant="supporting">
                    No gang tactics yet.
                    {yours && toGenerate > 0 ? " Roll for them above." : ""}
                </Text>
            )}
            {cards.length > 0 && (
                <Text className="n26-tactics-disclaimer" variant="supporting">
                    All text is provided for reference only. Please consult the
                    official Necromunda Skirmish books/journals for official
                    wording.
                </Text>
            )}
        </>
    );
    return (
        <div
            className={`n26-tactics-island ${printView ? "n26-tactics-print-view" : ""}`}
            style={
                {
                    "--tactic-scale": scale / 100,
                    "--tactic-columns": columns,
                    "--tactic-screen-scale": screenScale,
                } as CSSProperties
            }
        >
            {printView ? (
                <div className="n26-tactics-print-toolbar">
                    <ButtonLink href={props.rollUrl}>
                        Back to gang tactics
                    </ButtonLink>
                    <Field label="Print scale (%)" htmlFor="tactic-print-scale">
                        <Input
                            id="tactic-print-scale"
                            type="number"
                            min={25}
                            max={200}
                            value={scaleInput}
                            onChange={(event) =>
                                setScaleInput(event.target.value)
                            }
                            onBlur={() => setScaleInput(String(scale))}
                        />
                    </Field>
                    <Field
                        label="Paper orientation"
                        htmlFor="tactic-orientation"
                    >
                        <NativeSelect
                            id="tactic-orientation"
                            value={orientation}
                            onChange={(event) =>
                                setOrientation(event.target.value)
                            }
                        >
                            <option value="portrait">Portrait</option>
                            <option value="landscape">Landscape</option>
                        </NativeSelect>
                    </Field>
                    <Text variant="supporting">
                        A4 preview · 76 × 111 mm cards at 100%.
                    </Text>
                    <style media="print">{`@page n26-tactics { size: A4 ${orientation}; }`}</style>
                    <Button variant="primary" onClick={() => window.print()}>
                        <Icon name="printer" strokeWidth={1.7} /> Print
                    </Button>
                </div>
            ) : (
                <>
                    <div className="n26-tactics-controls">
                        {yours && toGenerate > 0 && (
                            <form
                                method="post"
                                onSubmit={submitRoll}
                                action={props.rollUrl}
                                className="flex flex-col gap-4"
                            >
                                <input
                                    type="hidden"
                                    name="csrfmiddlewaretoken"
                                    value={props.csrfToken}
                                />
                                <input
                                    type="hidden"
                                    name="revision"
                                    value={revision}
                                />
                                {rollError && (
                                    <InlineError>{rollError}</InlineError>
                                )}
                                <FieldErrors
                                    errors={props.errors.__all__ ?? []}
                                />
                                <div className="n26-tactics-sets">
                                    <RadioCards
                                        legend="Choose a Gang Tactics table"
                                        min="12rem"
                                        errors={props.errors.table}
                                    >
                                        {tableChoices.map((choice) => (
                                            <RadioCard
                                                key={choice.value}
                                                name="table"
                                                value={choice.value}
                                                label={choice.label}
                                                description={choice.description}
                                                reason={choice.description}
                                                checked={table === choice.value}
                                                disabled={
                                                    choice.full ||
                                                    toGenerate === 0
                                                }
                                                onChange={() =>
                                                    setTable(choice.value)
                                                }
                                            />
                                        ))}
                                    </RadioCards>
                                </div>
                                {tableChoices.length === 0 && (
                                    <Text variant="supporting">
                                        This gang has no Gang Tactics tables.
                                    </Text>
                                )}
                                <div className="flex flex-wrap items-end gap-3">
                                    {toGenerate === 1 ? (
                                        <>
                                            <input
                                                type="hidden"
                                                name="count"
                                                value="1"
                                            />
                                            <FieldErrors
                                                errors={
                                                    props.errors.count ?? []
                                                }
                                            />
                                        </>
                                    ) : (
                                        <div className="w-40">
                                            <Field
                                                label="Number to roll"
                                                htmlFor="tactics-count"
                                                errors={props.errors.count}
                                            >
                                                <Input
                                                    type="number"
                                                    id="tactics-count"
                                                    key={toGenerate}
                                                    name="count"
                                                    min={1}
                                                    max={toGenerate}
                                                    defaultValue={
                                                        props.count || "1"
                                                    }
                                                />
                                            </Field>
                                        </div>
                                    )}
                                    <Button
                                        type="submit"
                                        name="how"
                                        value="some"
                                        variant="primary"
                                        disabled={pending || !table}
                                    >
                                        {toGenerate === 1
                                            ? "Roll 1 tactic"
                                            : "Roll"}
                                    </Button>
                                    {toGenerate > 1 && (
                                        <Button
                                            type="submit"
                                            name="how"
                                            value="all"
                                            formNoValidate
                                            disabled={pending || !table}
                                        >
                                            Roll all ({toGenerate})
                                        </Button>
                                    )}
                                </div>
                            </form>
                        )}
                    </div>
                </>
            )}
            {editing && (
                <TacticNotes
                    card={editing}
                    actor={props.notesActor}
                    csrfToken={props.csrfToken}
                    url={
                        yours
                            ? props.notesUrl.replace("TACTIC", editing.pk)
                            : ""
                    }
                    close={() => setEditing(null)}
                    saved={(note, confirmed) => {
                        setCards((current) =>
                            current.map((one) =>
                                one.pk === editing.pk
                                    ? {
                                          ...one,
                                          notes: note.notes,
                                          notes_revision: note.revision,
                                          notes_content: note.content,
                                      }
                                    : one,
                            ),
                        );
                        if (confirmed)
                            window.dispatchEvent(
                                new CustomEvent("toast", {
                                    detail: {
                                        message: `Saved notes on ${editing.name}.`,
                                        variant: "success",
                                    },
                                }),
                            );
                    }}
                />
            )}
            <section
                className="n26-tactics-collection"
                aria-label="Gang tactics"
            >
                {printView ? (
                    gallery
                ) : (
                    <Card
                        flush
                        header={
                            <div className="n26-tactics-heading">
                                <SectionHeading level={2}>
                                    Gang tactics{" "}
                                    <Text as="span" variant="supporting">
                                        {cards.length}
                                    </Text>
                                </SectionHeading>
                                {yours && (
                                    <Button
                                        size="sm"
                                        id="tactics-bonus-action"
                                        onClick={openBonus}
                                        disabled={
                                            pending ||
                                            !bonusChoices?.some(
                                                (choice) => !choice.full,
                                            )
                                        }
                                    >
                                        <Icon name="plus" /> Generate bonus card
                                    </Button>
                                )}
                            </div>
                        }
                    >
                        <div className="n26-tactics-card-body">
                            {cards.length > 0 && (
                                <div className="n26-tactics-toolbar">
                                    <div className="n26-tactics-selection">
                                        <div className="flex items-center gap-2">
                                            <Checkbox
                                                aria-label="Select all cards"
                                                checked={
                                                    selected.size ===
                                                    cards.length
                                                }
                                                ref={(node) => {
                                                    if (node)
                                                        node.indeterminate =
                                                            selected.size > 0 &&
                                                            selected.size <
                                                                cards.length;
                                                }}
                                                onChange={(event) =>
                                                    event.target.checked
                                                        ? selectAll()
                                                        : selectNone()
                                                }
                                            />
                                            <SelectionLinks
                                                onAll={selectAll}
                                                onNone={selectNone}
                                            />
                                            <StatusText as="span">
                                                {selected.size} selected
                                            </StatusText>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            <Button
                                                size="sm"
                                                id="tactics-print-action"
                                                onClick={printSelected}
                                            >
                                                <Icon name="printer" /> Print
                                            </Button>
                                            {yours && (
                                                <MenuButton
                                                    size="sm"
                                                    label="Gang tactics actions"
                                                    title={
                                                        selected.size
                                                            ? "Selected card actions"
                                                            : "Select cards for more actions"
                                                    }
                                                    disabled={
                                                        !selected.size ||
                                                        pending
                                                    }
                                                    trigger={
                                                        <Icon
                                                            name="ellipsis-vertical"
                                                            strokeWidth={1.7}
                                                        />
                                                    }
                                                >
                                                    <MenuAction
                                                        onClick={() =>
                                                            changeSelected(
                                                                "reroll",
                                                            )
                                                        }
                                                    >
                                                        <Icon name="rotate-cw" />{" "}
                                                        Re-roll
                                                    </MenuAction>
                                                    <MenuAction
                                                        tone="danger"
                                                        onClick={() =>
                                                            changeSelected(
                                                                "delete",
                                                            )
                                                        }
                                                    >
                                                        <Icon name="trash-2" />{" "}
                                                        Delete
                                                    </MenuAction>
                                                </MenuButton>
                                            )}
                                        </div>
                                    </div>
                                    <div className="n26-tactics-view-controls">
                                        <div
                                            className="n26-tactics-size-control"
                                            role="group"
                                            aria-label="Card zoom"
                                        >
                                            <Button
                                                size="sm"
                                                variant="ghost"
                                                aria-label="Zoom out"
                                                title="Zoom out"
                                                disabled={
                                                    columns === MAX_COLUMNS
                                                }
                                                onClick={() =>
                                                    setColumns((current) =>
                                                        Math.min(
                                                            MAX_COLUMNS,
                                                            current + 1,
                                                        ),
                                                    )
                                                }
                                            >
                                                <Icon
                                                    name="zoom-out"
                                                    strokeWidth={1.7}
                                                />
                                            </Button>
                                            <Input
                                                type="range"
                                                min={MIN_COLUMNS}
                                                max={MAX_COLUMNS}
                                                step="1"
                                                value={
                                                    MIN_COLUMNS +
                                                    MAX_COLUMNS -
                                                    columns
                                                }
                                                aria-label="Card size"
                                                aria-valuetext={`${columns} cards across`}
                                                onChange={(event) =>
                                                    setColumns(
                                                        MIN_COLUMNS +
                                                            MAX_COLUMNS -
                                                            Number(
                                                                event.target
                                                                    .value,
                                                            ),
                                                    )
                                                }
                                            />
                                            <Button
                                                size="sm"
                                                variant="ghost"
                                                aria-label="Zoom in"
                                                title="Zoom in"
                                                disabled={
                                                    columns === MIN_COLUMNS
                                                }
                                                onClick={() =>
                                                    setColumns((current) =>
                                                        Math.max(
                                                            MIN_COLUMNS,
                                                            current - 1,
                                                        ),
                                                    )
                                                }
                                            >
                                                <Icon
                                                    name="zoom-in"
                                                    strokeWidth={1.7}
                                                />
                                            </Button>
                                        </div>
                                        <div
                                            className="n26-tactics-layout"
                                            role="group"
                                            aria-label="Card layout"
                                        >
                                            {(
                                                [
                                                    [
                                                        "grid",
                                                        "Grid",
                                                        "layout-grid",
                                                    ],
                                                    [
                                                        "carousel",
                                                        "Carousel",
                                                        "gallery-horizontal",
                                                    ],
                                                ] as const
                                            ).map(([value, label, icon]) => (
                                                <Button
                                                    key={value}
                                                    size="sm"
                                                    aria-label={label}
                                                    title={label}
                                                    aria-pressed={
                                                        layout === value
                                                    }
                                                    onClick={() =>
                                                        chooseLayout(value)
                                                    }
                                                >
                                                    <Icon
                                                        name={icon}
                                                        strokeWidth={1.7}
                                                    />
                                                </Button>
                                            ))}
                                        </div>
                                    </div>
                                </div>
                            )}

                            {gallery}
                        </div>
                    </Card>
                )}
            </section>
            {bonusOpen && (
                <Dialog
                    title="Generate bonus card"
                    lead="Draw extra tactics from any set. Bonus cards do not count against what the gang's Leader and Champions allow. The gang's log records the draw."
                    pending={pending}
                    onDismiss={() => {
                        if (!pending) setBonusOpen(false);
                    }}
                    onSubmit={(event) => {
                        event.preventDefault();
                        void submitChange();
                    }}
                >
                    <Field label="Draw from" htmlFor="tactic-bonus-table">
                        <NativeSelect
                            id="tactic-bonus-table"
                            value={bonusTable}
                            disabled={pending}
                            onChange={(event) =>
                                setBonusTable(event.target.value)
                            }
                        >
                            {bonusChoices.map((choice) => (
                                <option
                                    key={choice.value}
                                    value={choice.value}
                                    disabled={choice.full}
                                >
                                    {choice.label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                    <Field label="Number to draw" htmlFor="tactic-bonus-count">
                        <Input
                            type="number"
                            id="tactic-bonus-count"
                            min={1}
                            value={bonusCount}
                            disabled={pending}
                            onChange={(event) =>
                                setBonusCount(event.target.value)
                            }
                        />
                    </Field>
                    {error && <InlineError>{error}</InlineError>}
                    <FormActions>
                        <Button
                            disabled={pending}
                            onClick={() => setBonusOpen(false)}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="submit"
                            variant="success"
                            disabled={pending || !bonusTable || !bonusCount}
                        >
                            {pending ? "Drawing…" : "Draw"}
                        </Button>
                    </FormActions>
                </Dialog>
            )}
            {action && (
                <Dialog
                    title={`${action.kind === "delete" ? "Delete" : "Re-roll"} ${action.keys.length === 1 ? cards.find((card) => card.pk === action.keys[0])?.name : `${action.keys.length} gang tactics`}`}
                    lead={
                        action.kind === "delete"
                            ? "These tactics can be generated again. The gang's log records the deletion."
                            : "Roll new tactics to replace the selected cards. The gang's log records the re-roll."
                    }
                    pending={pending}
                    returnFocusId={action.returnFocusId}
                    onDismiss={() => {
                        if (!pending) setAction(null);
                    }}
                    onSubmit={(event) => {
                        event.preventDefault();
                        void submitChange();
                    }}
                >
                    <Text as="ul" variant="small" className="list-disc pl-5">
                        {cards
                            .filter((card) => action.keys.includes(card.pk))
                            .map((card) => (
                                <li key={card.pk}>{card.name}</li>
                            ))}
                    </Text>
                    {action.kind === "reroll" && (
                        <Field
                            label={
                                action.keys.length === 1
                                    ? "Choose gang tactics set"
                                    : "Re-roll all selected cards from"
                            }
                            htmlFor="tactic-reroll-table"
                        >
                            <NativeSelect
                                id="tactic-reroll-table"
                                value={actionTable}
                                disabled={pending}
                                onChange={(event) =>
                                    setActionTable(event.target.value)
                                }
                            >
                                {rerollChoices(action.keys).map((choice) => (
                                    <option
                                        key={choice.value}
                                        value={choice.value}
                                        disabled={choice.full}
                                    >
                                        {choice.label}
                                    </option>
                                ))}
                            </NativeSelect>
                        </Field>
                    )}
                    {action.kind === "reroll" && action.keys.length > 1 && (
                        <Text variant="supporting">
                            Every selected card is re-rolled on this set. To use
                            different sets, select and re-roll the cards for
                            each set separately.
                        </Text>
                    )}
                    {error && <InlineError>{error}</InlineError>}
                    <FormActions>
                        <Button
                            disabled={pending}
                            onClick={() => setAction(null)}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="submit"
                            variant="success"
                            disabled={
                                pending ||
                                (action.kind === "reroll" && !actionTable)
                            }
                        >
                            {pending
                                ? "Saving…"
                                : action.kind === "delete"
                                  ? "Delete"
                                  : "Re-roll"}
                        </Button>
                    </FormActions>
                </Dialog>
            )}
        </div>
    );
}
