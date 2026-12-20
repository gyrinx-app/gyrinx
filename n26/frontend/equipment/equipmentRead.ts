import { SignInRequired } from "../http/command";
import type { EquipProps } from "./types";
import { isEquipPage } from "./validate";

export type Visit = {
    href: string;
    mode: "panel" | "list" | "fighter" | "history" | "card";
    notice?: string;
};

export function setReceiptKey(key: string | null) {
    const url = new URL(location.href);
    if (key) url.searchParams.set("recover", key);
    else url.searchParams.delete("recover");
    if (url.href !== location.href)
        history.replaceState(history.state, "", url.href);
}

export function sameHolder(page: EquipProps, next: EquipProps) {
    return (
        next.navigationKey === page.navigationKey &&
        next.gangHref === page.gangHref &&
        next.recoveryKey === page.recoveryKey &&
        next.displayHref === page.displayHref &&
        next.commandHref === page.commandHref
    );
}

export { SignInRequired };

async function readPage(endpoint: URL, signal: AbortSignal) {
    if (endpoint.origin !== location.origin) throw new Error();
    const response = await fetch(endpoint, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
        redirect: "error",
        cache: "no-store",
        signal,
    });
    if (response.status === 401) throw new SignInRequired();
    if (
        !response.ok ||
        !response.headers.get("content-type")?.includes("application/json")
    )
        throw new Error();
    const data = (await response.json()) as { page?: unknown } | null;
    if (
        !isEquipPage(data?.page) ||
        !data.page.csrfToken ||
        !data.page.requestKey ||
        !data.page.recoveryKey
    )
        throw new Error();
    return data.page;
}

// A fighter can be reached by a tab, switcher search, or browser history.
export async function readFighterEquipment(target: URL, signal: AbortSignal) {
    if (
        target.origin !== location.origin ||
        !target.pathname.endsWith("/equip/")
    )
        throw new Error();
    const endpoint = new URL("display/", target);
    endpoint.search = target.search;
    const next = await readPage(endpoint, signal);
    if (
        !next.model ||
        !target.pathname.endsWith(
            "/" + next.model.card.stored.id + "/equip/",
        ) ||
        new URL(next.action, location.href).pathname !== target.pathname ||
        new URL(next.listingHref, location.href).pathname !== target.pathname ||
        new URL(next.displayHref, location.href).pathname !==
            endpoint.pathname ||
        new URL(next.commandHref, location.href).pathname !==
            new URL("command/", target).pathname
    )
        throw new Error();
    return next;
}

export async function readEquipment(
    page: EquipProps,
    target: URL,
    signal: AbortSignal,
): Promise<EquipProps> {
    if (target.origin !== location.origin) throw new Error();
    if (target.pathname !== new URL(page.action, location.href).pathname) {
        if (!page.model) throw new Error();
        const next = await readFighterEquipment(target, signal);
        if (
            next.navigationKey !== page.navigationKey ||
            next.gangHref !== page.gangHref ||
            next.recoveryKey === page.recoveryKey
        )
            throw new Error();
        return next;
    }
    const endpoint = new URL(page.displayHref, location.href);
    endpoint.search = target.search;
    const next = await readPage(endpoint, signal);
    if (
        !sameHolder(page, next) ||
        new URL(next.action, location.href).pathname !== target.pathname ||
        new URL(next.listingHref, location.href).pathname !== target.pathname
    )
        throw new Error();
    return next;
}
