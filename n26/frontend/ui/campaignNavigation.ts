import { useEffect, useEffectEvent, useRef, useState } from "react";

const VIEW_KEYS = ["sort", "group", "asset_sort", "asset_group"];

export function campaignViewHref(
    href: string,
    search = window.location.search,
) {
    const url = new URL(href, window.location.href);
    const query = new URLSearchParams(search);
    for (const key of VIEW_KEYS) {
        if (query.has(key)) url.searchParams.set(key, query.get(key)!);
        else url.searchParams.delete(key);
    }
    return url.pathname + url.search + url.hash;
}

export function useCampaignDialogRequests() {
    const requests = useRef(new Set<unknown>());
    const [pending, setPending] = useState(false);
    useEffect(() => {
        function changed(event: Event) {
            const { request, pending } = (
                event as CustomEvent<{ request: unknown; pending: boolean }>
            ).detail;
            if (pending) requests.current.add(request);
            else requests.current.delete(request);
            setPending(requests.current.size > 0);
        }
        window.addEventListener("n26:campaign-dialog-request", changed);
        return () =>
            window.removeEventListener("n26:campaign-dialog-request", changed);
    }, []);
    return { pending, requests };
}

export async function openCampaignDialog(
    source: HTMLElement | null,
    href: string,
) {
    const htmx = (
        window as Window & {
            htmx?: {
                ajax: (
                    method: string,
                    href: string,
                    options: { source: HTMLElement; swap: string },
                ) => Promise<unknown>;
            };
        }
    ).htmx;
    if (!source || !htmx) throw new Error("Dialog unavailable");
    let answered = false;
    const view = window.location.pathname + window.location.search;
    function received(event: Event) {
        if (window.location.pathname + window.location.search !== view) {
            event.preventDefault();
            return;
        }
        const xhr = (event as CustomEvent<{ xhr: XMLHttpRequest }>).detail.xhr;
        answered =
            xhr.status === 200 &&
            xhr.getResponseHeader("HX-Replace-Url") !== null;
    }
    source.addEventListener("htmx:beforeOnLoad", received);
    try {
        await htmx.ajax("GET", href, { source, swap: "none" });
        if (!answered) throw new Error("Dialog unavailable");
    } finally {
        source.removeEventListener("htmx:beforeOnLoad", received);
    }
}

export function guardDialogSubmission(
    form: HTMLFormElement,
    refresh: () => void,
) {
    const view = window.location.pathname + window.location.search;
    form.addEventListener(
        "htmx:beforeOnLoad",
        (event) => {
            if (window.location.pathname + window.location.search !== view) {
                event.preventDefault();
                // Reload the current view after a write to display its
                // updated data.
                refresh();
            }
        },
        { once: true },
    );
}

export async function runCampaignDialog(
    open: () => Promise<unknown> | undefined,
) {
    const request = {};
    const notify = (pending: boolean) =>
        window.dispatchEvent(
            new CustomEvent("n26:campaign-dialog-request", {
                detail: { request, pending },
            }),
        );
    notify(true);
    try {
        await open();
    } finally {
        notify(false);
    }
}

const DIALOG_HOSTS = [
    "n26-campaign-state-dialog-host",
    "n26-asset-dialog-host",
    "n26-roll-dialog-host",
];
let dialogUsers = 0;

function restoreCampaignDialogs() {
    for (const id of DIALOG_HOSTS) {
        document
            .querySelector<HTMLDialogElement>(`#${id} dialog[open]`)
            ?.close("n26-history");
    }
}

function campaignDialogSubmitting(event: Event) {
    const form = event.target;
    const verb = (event as CustomEvent<{ requestConfig: { verb: string } }>)
        .detail.requestConfig.verb;
    if (
        verb.toLowerCase() !== "post" ||
        !(form instanceof HTMLFormElement) ||
        !form.closest(DIALOG_HOSTS.map((id) => `#${id}`).join(", "))
    )
        return;
    guardDialogSubmission(form, () => window.location.reload());
}

/** Share one set of page-dialog listeners across independently mounted islands. */
export function registerCampaignDialogLifecycle() {
    if (dialogUsers++ === 0) {
        window.addEventListener("popstate", restoreCampaignDialogs);
        document.addEventListener(
            "htmx:beforeRequest",
            campaignDialogSubmitting,
        );
    }
    let disposed = false;
    return () => {
        if (disposed) return;
        disposed = true;
        if (--dialogUsers === 0) {
            window.removeEventListener("popstate", restoreCampaignDialogs);
            document.removeEventListener(
                "htmx:beforeRequest",
                campaignDialogSubmitting,
            );
        }
    };
}

/** A roll affects the inventory, gangs, setup checklist and recent activity together. */
type CampaignChanges = {
    href: string;
    gangs: { gangs: unknown[]; counters: unknown[]; labels: unknown[] };
    assets: { typeId: string; entries: unknown[] }[];
    activity: { acts: unknown[]; earlier: string };
    setup: { storageKey: string; items: unknown[] } | null;
};
export function applyCampaignChanges(data: unknown) {
    const changes = data as CampaignChanges | null;
    if (
        !changes ||
        changes.href !== location.pathname ||
        !Array.isArray(changes.gangs?.gangs) ||
        !Array.isArray(changes.gangs.counters) ||
        !Array.isArray(changes.gangs.labels) ||
        !Array.isArray(changes.assets) ||
        !changes.assets.every((t) => t?.typeId && Array.isArray(t.entries)) ||
        !Array.isArray(changes.activity?.acts) ||
        (changes.setup !== null && !Array.isArray(changes.setup?.items))
    )
        return false;
    window.dispatchEvent(
        new CustomEvent("n26:campaign-updated", { detail: changes }),
    );
    return true;
}

export function useCampaignChanges(apply: (changes: CampaignChanges) => void) {
    const receive = useEffectEvent(apply);
    useEffect(() => {
        function changed(event: Event) {
            receive((event as CustomEvent<CampaignChanges>).detail);
        }
        window.addEventListener("n26:campaign-updated", changed);
        return () =>
            window.removeEventListener("n26:campaign-updated", changed);
    }, []);
}

/** Let the single campaign roll editor handle links from both tables. */
export async function openCampaignRoll(href: string) {
    const request: { href: string; opening?: Promise<void> } = { href };
    window.dispatchEvent(
        new CustomEvent("n26:campaign-roll", { detail: request }),
    );
    if (request.opening) await request.opening;
    else window.location.assign(href);
}
