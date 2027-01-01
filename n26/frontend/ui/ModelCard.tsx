import { StatusDialog, type StatusDialogData } from "./StatusDialog";
import { useBusyControl } from "./Busy";
import cotton from "../generated/cotton.json";
import {
    useCallback,
    useEffect,
    useId,
    useRef,
    useState,
    type MouseEvent,
    type ReactNode,
} from "react";
import { useAnchoredPlacement, useDismiss } from "./anchoredPanel";
import {
    Badge,
    Button,
    ButtonLink,
    HelpPopover,
    Icon,
    RatingReceipt,
    Tooltip,
    type RatingReceiptProps,
} from "./index";
import {
    ModelPreview,
    isModelPreview,
    type ModelPreviewProps,
} from "./ModelPreview";
import { CardControlsContext, type CardControls } from "./CardChoice";

type StoredFacts = {
    id: string;
    renameHref: string;
    ownerLabel?: string;
    status: string;
    statusLabel: string;
    statusColour: "ink" | "amber" | "red";
    statusHref: string;
    imageHref: string;
    modelCardsHref: string;
    injuryHref?: string;
    baseRatingHref?: string;
    ratingReceipt?: RatingReceiptProps | null;
    rankTitles: string[];
    foundingBudget: boolean;
    tradePointsLeft: number | null;
    personalAction: string;
    ratingOverride: { baseRating?: number; defaultBaseRating?: number };
};
export function FoundingMark({ className = "size-4" }: { className?: string }) {
    return (
        <span className={cotton.modelCard.foundingMark}>
            <Icon name="flag" className={className} />
        </span>
    );
}
export type ModelCardData = ModelPreviewProps & { stored: StoredFacts };

export function ModelCardTools({ stored }: { stored: StoredFacts }) {
    return (
        <>
            {stored.imageHref && <ModelPicture href={stored.imageHref} />}
            {stored.injuryHref && (
                <ButtonLink
                    href={stored.injuryHref}
                    size="xs"
                    variant="ghost"
                    compact
                >
                    Record injury
                </ButtonLink>
            )}
            {stored.modelCardsHref && (
                <ButtonLink
                    href={stored.modelCardsHref}
                    variant="ghost"
                    size="xs"
                    className={cotton.modelCard.compactLink}
                    aria-label="Model cards"
                >
                    <span className="n26-icon-only">
                        <Icon name="layers" className="size-3.5" />
                    </span>
                </ButtonLink>
            )}
        </>
    );
}

export function ModelPicture({ href }: { href: string }) {
    const id = useId();
    const root = useRef<HTMLSpanElement>(null);
    const trigger = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const [open, setOpen] = useState(false);
    useDismiss(root, trigger, open, () => setOpen(false));
    const style = useAnchoredPlacement({
        open,
        trigger,
        panel,
        width: "content",
        minWidth: "12rem",
        align: "end",
        gap: 4,
        margin: 8,
        clampHeight: true,
    });
    return (
        <span ref={root} className="inline-block">
            <button
                ref={trigger}
                type="button"
                aria-label="Show this model's picture"
                aria-haspopup="dialog"
                aria-expanded={open}
                aria-controls={open ? id : undefined}
                className={cotton.modelCard.pictureTrigger}
                onClick={() => setOpen(!open)}
            >
                <span className="n26-icon-only">
                    <Icon name="image" className="size-3.5" />
                </span>
            </button>
            {open && (
                <div
                    ref={panel}
                    id={id}
                    role="dialog"
                    aria-label="Model picture"
                    className={`${cotton.actionMenu.panel} fixed p-1`}
                    style={style}
                >
                    <img
                        src={href}
                        alt="Model picture"
                        className="w-56 max-w-[75vw] rounded-control"
                    />
                </div>
            )}
        </span>
    );
}

export function StatusTrigger({
    id,
    href,
    label,
    colour,
    pending,
    open,
}: {
    id?: string;
    href: string;
    label: string;
    colour: StoredFacts["statusColour"];
    pending: boolean;
    open: (event: MouseEvent<HTMLAnchorElement>) => void;
}) {
    const busyProps = useBusyControl(pending);
    return label ? (
        <a
            {...busyProps}
            id={id}
            href={href}
            onClick={open}
            className={cotton.modelCard.status[colour]}
        >
            {label}
        </a>
    ) : (
        <ButtonLink
            busy={pending}
            id={id}
            href={href}
            onClick={open}
            size="xs"
            variant="ghost"
            className={`${cotton.modelCard.compactLink} !text-muted !font-normal`}
        >
            Active
        </ButtonLink>
    );
}

export function ModelStatusLink({
    id,
    href,
    label,
    colour,
    sheetDialog = false,
}: {
    id?: string;
    href: string;
    label: string;
    colour: StoredFacts["statusColour"];
    sheetDialog?: boolean;
}) {
    const [confirmation, setConfirmation] = useState<{
        data: StatusDialogData;
        csrfToken: string;
    } | null>(null);
    const [pending, setPending] = useState(false);
    const request = useRef<AbortController | null>(null);
    const anchor = useRef<HTMLAnchorElement | null>(null);
    const original = useRef("");
    const loadConfirmation = useCallback(async () => {
        const controller = new AbortController();
        request.current = controller;
        setPending(true);
        try {
            const response = await fetch(href, {
                headers: { Accept: "application/json" },
                signal: controller.signal,
            });
            if (!response.ok) throw new Error();
            const payload = await response.json();
            if (!payload.data || !payload.csrfToken) throw new Error();
            if (controller.signal.aborted) return;
            history.replaceState(history.state, "", href);
            setConfirmation(payload);
        } catch {
            if (!controller.signal.aborted) location.assign(href);
        } finally {
            if (request.current === controller) request.current = null;
            if (!controller.signal.aborted) setPending(false);
        }
    }, [href]);
    useEffect(() => {
        function close() {
            request.current?.abort();
            setConfirmation(null);
            setPending(false);
        }
        function reconcile() {
            close();
            if (
                sheetDialog &&
                new URL(href, location.href).href === location.href
            ) {
                const destination = new URL(href, location.href);
                destination.searchParams.delete("status");
                destination.searchParams.delete("ransom");
                original.current = destination.href;
                void loadConfirmation();
            }
        }
        window.addEventListener("n26:open-model-status", close);
        window.addEventListener("popstate", reconcile);
        return () => {
            request.current?.abort();
            window.removeEventListener("n26:open-model-status", close);
            window.removeEventListener("popstate", reconcile);
        };
    }, [href, sheetDialog, loadConfirmation]);
    async function open(event: MouseEvent<HTMLAnchorElement>) {
        if (
            !sheetDialog ||
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.altKey ||
            event.shiftKey
        )
            return;
        event.preventDefault();
        if (request.current) return;
        window.dispatchEvent(new Event("n26:open-model-status"));
        anchor.current = event.currentTarget;
        original.current = location.href;
        void loadConfirmation();
    }
    return (
        <>
            <StatusTrigger
                id={id}
                href={href}
                label={label}
                colour={colour}
                pending={pending}
                open={open}
            />
            {confirmation && (
                <StatusDialog
                    {...confirmation}
                    onDismiss={() => {
                        history.replaceState(
                            history.state,
                            "",
                            original.current,
                        );
                        setConfirmation(null);
                        anchor.current?.focus();
                    }}
                />
            )}
        </>
    );
}

export function ModelCard({
    card,
    label,
    editHref,
    ownerAction,
    statusAction,
    actions,
    toolsInTabs = false,
    plain = false,
    children,
    ...controls
}: CardControls & {
    card: ModelCardData;
    label?: string;
    editHref?: string;
    ownerAction?: ReactNode;
    statusAction?: ReactNode;
    actions?: ReactNode;
    toolsInTabs?: boolean;
    plain?: boolean;
    children?: ReactNode;
}) {
    const stored = card.stored;
    const override = stored.ratingOverride;
    return (
        <CardControlsContext.Provider value={controls}>
            <ModelPreview
                {...card}
                presentation={{
                    fighterId: stored.id,
                    plain,
                    toolsInTabs,
                    label: label ?? `${card.name} model card`,
                    editHref,
                    dead: stored.status === "dead",
                    ownerAction:
                        ownerAction ??
                        (stored.ownerLabel && (
                            <Tooltip
                                size="sm"
                                label={stored.ownerLabel}
                                closeOnActivate={false}
                            >
                                <Button
                                    type="button"
                                    variant="ghost"
                                    size="xs"
                                    compact
                                    aria-label={stored.ownerLabel}
                                >
                                    <span className="n26-icon-only">
                                        <Icon name="cat" className="size-3.5" />
                                    </span>
                                </Button>
                            </Tooltip>
                        )),
                    renameAction: ownerAction == null && stored.renameHref && (
                        <ButtonLink
                            href={stored.renameHref}
                            id={`n26-name-pencil-${stored.id}`}
                            size="xs"
                            variant="text"
                            className="n26-edit-link"
                            aria-label={`Rename ${card.name}`}
                            title="Rename"
                        >
                            <Icon name="pencil" className="" />
                        </ButtonLink>
                    ),
                    profileExtra: !!stored.rankTitles.length && (
                        <div className="mt-1 space-y-0.5 text-xs text-muted">
                            {stored.rankTitles.map((title) => (
                                <p key={title}>
                                    <span className="font-medium text-ink-900 dark:text-ink-100">
                                        {title}
                                    </span>
                                </p>
                            ))}
                        </div>
                    ),
                    figures: (
                        <>
                            {stored.foundingBudget && (
                                <>
                                    <Tooltip
                                        size="sm"
                                        closeOnActivate={false}
                                        label={`This model can spend these Trade Points at the Trading Post while the ${stored.personalAction} action is open.`}
                                    >
                                        <button
                                            type="button"
                                            className="text-muted focus-ring"
                                        >
                                            <span>
                                                <span className="inline-block align-[-0.1875em]">
                                                    <FoundingMark className="size-3.5" />
                                                </span>{" "}
                                                <span>
                                                    {stored.tradePointsLeft} TP
                                                </span>
                                            </span>
                                        </button>
                                    </Tooltip>
                                    <span
                                        aria-hidden="true"
                                        className="text-muted"
                                    >
                                        ·
                                    </span>
                                </>
                            )}
                            {stored.ratingReceipt ? (
                                <HelpPopover
                                    inline
                                    label={`${card.name}'s rating: ${card.rating}¢. Rating breakdown`}
                                    triggerContent={`${card.rating}¢`}
                                >
                                    <RatingReceipt {...stored.ratingReceipt} />
                                </HelpPopover>
                            ) : override.baseRating !== undefined ? (
                                <HelpPopover
                                    inline
                                    label={`${card.name}'s rating: ${card.rating}¢. Includes a base rating override`}
                                    triggerContent={`${card.rating}¢`}
                                >
                                    <>
                                        <p>
                                            Base rating overridden to{" "}
                                            {override.baseRating}¢.
                                        </p>
                                        <p>
                                            Base rating without an override:{" "}
                                            {override.defaultBaseRating}¢.
                                        </p>
                                        <p>
                                            Equipment and advancements add to
                                            this figure.
                                        </p>
                                    </>
                                </HelpPopover>
                            ) : (
                                <Tooltip
                                    label="Rating, including weapons and wargear"
                                    size="sm"
                                    closeOnActivate={false}
                                >
                                    <button
                                        type="button"
                                        className="cursor-help focus-ring"
                                    >
                                        {card.rating}¢
                                    </button>
                                </Tooltip>
                            )}
                            {stored.baseRatingHref && (
                                <ButtonLink
                                    href={stored.baseRatingHref}
                                    id={`n26-rating-pencil-${stored.id}`}
                                    size="xs"
                                    variant="text"
                                    className="n26-edit-link"
                                    aria-label={`Override ${card.name}'s base rating`}
                                    title="Override base rating"
                                >
                                    <Icon name="pencil" className="" />
                                </ButtonLink>
                            )}
                        </>
                    ),
                    actions: (
                        <div className={cotton.modelPreview.headerActions}>
                            {!toolsInTabs && (
                                <>
                                    <ModelCardTools stored={stored} />
                                    {actions}
                                </>
                            )}
                            {!stored.statusHref && stored.statusLabel && (
                                <Badge color={stored.statusColour}>
                                    {stored.statusLabel}
                                </Badge>
                            )}
                            {statusAction ??
                                (stored.statusHref && (
                                    <ModelStatusLink
                                        id={
                                            stored.id
                                                ? `n26-status-${stored.id}`
                                                : undefined
                                        }
                                        href={stored.statusHref}
                                        label={stored.statusLabel}
                                        colour={stored.statusColour}
                                    />
                                ))}
                        </div>
                    ),
                }}
            >
                {children}
            </ModelPreview>
        </CardControlsContext.Provider>
    );
}

const object = (value: unknown): value is Record<string, unknown> =>
    !!value && typeof value === "object" && !Array.isArray(value);
const list = (value: unknown, valid: (value: unknown) => boolean): boolean =>
    Array.isArray(value) && value.every(valid);
const texts = (value: Record<string, unknown>, names: string[]) =>
    names.every((name) => typeof value[name] === "string");
const sameOrigin = (value: unknown) => {
    if (typeof value !== "string") return false;
    try {
        return (
            new URL(value, window.location.href).origin ===
            window.location.origin
        );
    } catch {
        return false;
    }
};
export function isCardChoice(value: unknown): boolean {
    return (
        object(value) &&
        texts(value, [
            "key",
            "label",
            "href",
            "dismissHref",
            "restoreHref",
            "back",
        ]) &&
        ["resolved", "full", "several", "followsStatus"].every(
            (name) => typeof value[name] === "boolean",
        ) &&
        [value.href, value.dismissHref, value.restoreHref, value.back].every(
            sameOrigin,
        )
    );
}
function action(value: unknown): boolean {
    return (
        object(value) &&
        texts(value, ["label", "target", "tone"]) &&
        (value.separatorBefore === undefined ||
            typeof value.separatorBefore === "boolean") &&
        sameOrigin(value.target)
    );
}
function extras(value: unknown): boolean {
    return (
        object(value) &&
        (value.actions === undefined || list(value.actions, action)) &&
        (value.tiers === undefined || list(value.tiers, isCardChoice)) &&
        (value.choices === undefined ||
            list(
                value.choices,
                (item) =>
                    object(item) &&
                    (item.controls === undefined ||
                        list(item.controls, isCardChoice)),
            ))
    );
}
export function isModelCard(value: unknown): value is ModelCardData {
    if (!object(value)) return false;
    const stored = value.stored;
    if (!object(stored) || !isModelPreview(value)) return false;
    return (
        texts(stored, [
            "id",
            "renameHref",
            "status",
            "statusLabel",
            "statusColour",
            "statusHref",
            "imageHref",
            "modelCardsHref",
            "personalAction",
        ]) &&
        (stored.ownerLabel === undefined ||
            typeof stored.ownerLabel === "string") &&
        [stored.renameHref, stored.statusHref, stored.modelCardsHref].every(
            sameOrigin,
        ) &&
        (stored.injuryHref === undefined || sameOrigin(stored.injuryHref)) &&
        ["ink", "amber", "red"].includes(String(stored.statusColour)) &&
        typeof stored.foundingBudget === "boolean" &&
        (stored.tradePointsLeft === null ||
            typeof stored.tradePointsLeft === "number") &&
        list(stored.rankTitles, (value) => typeof value === "string") &&
        object(stored.ratingOverride) &&
        (stored.ratingOverride.baseRating === undefined ||
            (typeof stored.ratingOverride.baseRating === "number" &&
                typeof stored.ratingOverride.defaultBaseRating === "number")) &&
        value.details.every(
            (row) =>
                typeof row.editHref === "string" &&
                sameOrigin(row.editHref) &&
                row.parts.every((part) => {
                    if (part.kind === "choice")
                        return (
                            part.control === undefined ||
                            isCardChoice(part.control)
                        );
                    if (part.kind === "counter")
                        return (
                            part.control === undefined ||
                            (texts(part.control, [
                                "name",
                                "href",
                                "back",
                                "assignment",
                            ]) &&
                                typeof part.control.tallied === "number" &&
                                sameOrigin(part.control.href) &&
                                sameOrigin(part.control.back))
                        );
                    return part.lines.every(extras);
                }),
        ) &&
        value.weapons.every(
            (weapon) =>
                extras(weapon) &&
                (!weapon.accessorise || action(weapon.accessorise)) &&
                weapon.profiles.every(extras) &&
                weapon.accessories.every(extras),
        )
    );
}
