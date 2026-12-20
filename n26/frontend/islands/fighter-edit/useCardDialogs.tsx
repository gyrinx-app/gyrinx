import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { equipmentKinds } from "../../equipment/types";
import type {
    ModelDialogScreen,
    ModelNavigation,
    SavedDetail,
} from "../../equipment/types";
import { SignInRequired } from "../../http/command";
import { Alert, Button, ButtonLink } from "../../ui";
import { ReviewedDialog } from "./ReviewedDialog";
import type { FighterEditProps } from "./types";
import { readEditor } from "./useFighterEdit";

type Visit = {
    target: URL;
    kind:
        | "rename"
        | "rating"
        | "status"
        | "ransom"
        | (typeof equipmentKinds)[number];
    assignment?: string;
    id: string;
    from: string;
    trigger: HTMLElement;
    top: number;
    refresh: ModelDialogScreen["refresh"];
    returning?: { saved?: SavedDetail };
    failure?: { signIn: boolean };
    page?: FighterEditProps;
};

// A card link opens one history entry over the current tab. The Edit URL
// is also a working deep link if the user reloads or opens it in a new tab.
export function useCardDialogs(
    navigationKey: string,
    gangHref: string,
    signInHref: string,
) {
    const [visit, setVisit] = useState<Visit>();
    const restore = useRef<Visit | undefined>(undefined);
    const warning = useRef<HTMLDivElement>(null);
    const frozen = useRef<string | undefined>(undefined);
    const closing = useRef<Visit | undefined>(undefined);
    const entry = useRef<Visit | undefined>(undefined);

    const open: ModelNavigation["dialogs"]["open"] = (event, model, screen) => {
        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey ||
            !(event.target instanceof Element)
        )
            return;
        const link = event.target.closest<HTMLAnchorElement>("a[href]");
        if (
            !link ||
            link.target ||
            link.hasAttribute("download") ||
            !event.currentTarget.contains(link)
        )
            return;
        const { id, renameHref, statusHref, baseRatingHref } =
            model.card.stored;
        const edit = model.tabs.find(
            (tab) =>
                tab.href &&
                new URL(tab.href, location.href).pathname.endsWith("/edit/"),
        );
        if (!edit || !id) return;
        const target = new URL(edit.href, location.href);
        const url = new URL(link.href, location.href);
        if (
            target.origin !== location.origin ||
            url.origin !== location.origin ||
            !target.pathname.endsWith("/" + id + "/edit/")
        )
            return;
        if (
            url.pathname === target.pathname &&
            url.hash === "#n26-skills-box" &&
            !edit.current
        ) {
            event.preventDefault();
            if (!visit && !screen.blocked()) screen.openScreen(url.href);
            return;
        }
        const matches = (href?: string) =>
            href && new URL(href, location.href).href === url.href;
        const equipment =
            url.pathname === target.pathname && link.closest('[role="menu"]')
                ? equipmentKinds.find((name) => url.searchParams.get(name))
                : undefined;
        const assignment = equipment
            ? url.searchParams.get(equipment)!
            : undefined;
        let kind: Visit["kind"] | undefined = equipment;
        if (
            matches(renameHref) &&
            (url.searchParams.get("rename") === id ||
                (edit.current &&
                    url.pathname ===
                        target.pathname.replace(/edit\/$/, "rename/") &&
                    url.searchParams.get("back") === "edit"))
        )
            kind = "rename";
        else if (edit.current && matches(baseRatingHref)) kind = "rating";
        else if (
            url.pathname === gangHref &&
            (matches(statusHref) || (edit.current && !!statusHref))
        ) {
            if (url.searchParams.get("status") === id) kind = "status";
            if (url.searchParams.get("ransom") === id) kind = "ransom";
        }
        if (!kind) return;
        event.preventDefault();
        if (visit || screen.blocked()) return;
        if (edit.current && "here" in model && typeof model.here === "string")
            target.search = new URL(model.here, location.href).search;
        target.searchParams.set(
            kind,
            assignment ?? (kind === "rating" ? "1" : id),
        );
        const menu = link
            .closest('[role="menu"]')
            ?.getAttribute("aria-labelledby");
        const trigger = (menu && document.getElementById(menu)) || link;
        const request: Visit = {
            trigger,
            top: trigger.getBoundingClientRect().top,
            from: location.href,
            id,
            target,
            kind,
            assignment,
            refresh: screen.refresh,
        };
        // Back must cancel even the first read without replacing the earlier tab.
        history.pushState(
            { ...history.state, htmx: false, cardDialog: request.from },
            "",
            target,
        );
        entry.current = request;
        setVisit(request);
    };

    useEffect(() => {
        if (!visit || visit.page || visit.failure) return;
        const controller = new AbortController();
        const { signal } = controller;
        async function read(request: Visit) {
            if (request.returning) {
                await request.refresh(signal, request.returning.saved);
                if (signal.aborted) return;
                restore.current = request;
                setVisit(undefined);
                return;
            }
            const page = await readEditor(request.target.href, signal);
            if (signal.aborted) return;
            const confirmation = request.assignment
                ? !page.equipmentDialog ||
                  (page.equipmentDialog.kind === request.kind &&
                      page.equipmentDialog.assignment === request.assignment)
                : request.kind === "rename"
                  ? page.renameDialog
                  : request.kind === "rating"
                    ? page.ratingDialog
                    : page.statusDialog?.kind === request.kind;
            if (
                page.navigationKey !== navigationKey ||
                page.gangHref !== gangHref ||
                page.id !== request.id ||
                new URL(page.here, location.href).origin !== location.origin ||
                new URL(page.here, location.href).pathname !==
                    request.target.pathname ||
                !confirmation
            )
                throw new Error();
            setVisit({ ...request, page });
        }
        void read(visit).catch((error) => {
            if (!signal.aborted)
                setVisit({
                    ...visit,
                    failure: { signIn: error instanceof SignInRequired },
                });
        });
        return () => controller.abort();
    }, [visit, navigationKey, gangHref]);

    useLayoutEffect(() => {
        if (visit?.failure) warning.current?.focus();
        const previous = restore.current;
        if (!previous || visit) return;
        restore.current = undefined;
        const pencil = previous.kind === "rename" ? "name" : previous.kind;
        const link = previous.trigger.isConnected
            ? previous.trigger
            : previous.assignment
              ? document.getElementById(`n26-name-pencil-${previous.id}`)
              : document.getElementById(
                    pencil === "name" || pencil === "rating"
                        ? `n26-${pencil}-pencil-${previous.id}`
                        : `n26-status-${previous.id}`,
                );
        if (link) {
            const top = link.getBoundingClientRect().top - previous.top;
            if (top) window.scrollBy({ top, behavior: "instant" });
            link.focus({ preventScroll: true });
        } else document.querySelector<HTMLElement>("main h1")?.focus();
    }, [visit]);

    function finish(request: Visit) {
        closing.current = undefined;
        frozen.current = undefined;
        if (location.href !== request.from)
            history.replaceState(
                { ...history.state, htmx: false, cardDialog: undefined },
                "",
                request.from,
            );
        if (request.returning) setVisit(request);
        else {
            restore.current = request;
            setVisit(undefined);
        }
    }
    function close(refresh = false, revision?: string) {
        if (!visit || closing.current) return;
        const saved =
            revision && visit.page
                ? { before: visit.page.editRevisions.details, after: revision }
                : undefined;
        const request = {
            ...visit,
            page: undefined,
            failure: undefined,
            returning: refresh ? { saved } : undefined,
        };
        if (
            history.state?.cardDialog === visit.from &&
            location.href === visit.target.href
        ) {
            closing.current = request;
            history.back();
        } else finish(request);
    }
    function handleHistory(screen: ModelDialogScreen) {
        if (!visit) {
            // Forward rechecks permissions and the current terms of the dialog.
            const prior = entry.current;
            if (
                !prior?.trigger.isConnected ||
                history.state?.cardDialog !== prior.from ||
                location.href !== prior.target.href ||
                screen.blocked()
            )
                return false;
            setVisit({ ...prior, refresh: screen.refresh });
            return true;
        }
        if (closing.current) finish(closing.current);
        else if (visit.returning || frozen.current) {
            // A save or its receipt must be resolved before leaving the card.
            history.pushState(
                {
                    ...history.state,
                    htmx: false,
                    cardDialog: visit.page ? visit.from : undefined,
                },
                "",
                visit.page ? (frozen.current ?? visit.target) : visit.from,
            );
        } else finish(visit);
        return true;
    }
    const dialog = visit?.page ? (
        <ReviewedDialog
            page={visit.page}
            resumeEquipment={!!visit.assignment}
            onDismiss={() => close()}
            onRefresh={(revision) => close(true, revision)}
            onFrozen={(value) => {
                frozen.current = value ? location.href : undefined;
            }}
            returnFocusId={visit.trigger.id || undefined}
        />
    ) : visit?.failure ? (
        <Alert ref={warning} tabIndex={-1} tone="error" dismissible={false}>
            {visit.failure.signIn
                ? "Sign in again to see this model."
                : visit.returning
                  ? "The model could not be refreshed. Check the latest details before making another change."
                  : "Could not open the model. Your changes are still here."}{" "}
            <Button
                size="sm"
                onClick={() => setVisit({ ...visit, failure: undefined })}
            >
                Try again
            </Button>{" "}
            {visit.failure.signIn && (
                <ButtonLink
                    size="sm"
                    variant="ghost"
                    target="_blank"
                    rel="noopener"
                    href={signInHref}
                >
                    Sign in again
                </ButtonLink>
            )}
            {visit.returning ? (
                <ButtonLink size="sm" variant="ghost" href={gangHref}>
                    Return to gang
                </ButtonLink>
            ) : (
                <Button size="sm" variant="ghost" onClick={() => close()}>
                    Cancel
                </Button>
            )}
        </Alert>
    ) : null;
    return {
        open,
        handleHistory,
        pending: !!visit,
        control:
            visit && !visit.page && !visit.failure
                ? visit.trigger.dataset.busyId
                : undefined,
        dialog,
    };
}
