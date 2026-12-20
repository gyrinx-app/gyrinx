import type { EquipProps } from "./types";
import { isEquipPage } from "./validate";

export type Visit = {
    href: string;
    mode: "panel" | "list" | "fighter" | "history";
};

export function sameHolder(page: EquipProps, next: EquipProps) {
    return (
        next.navigationKey === page.navigationKey &&
        next.gangHref === page.gangHref &&
        next.recoveryKey === page.recoveryKey &&
        next.displayHref === page.displayHref &&
        next.commandHref === page.commandHref
    );
}

export class SignInRequired extends Error {}

export async function readEquipment(
    page: EquipProps,
    target: URL,
    signal: AbortSignal,
): Promise<EquipProps> {
    if (target.origin !== location.origin) throw new Error();
    const current = new URL(page.action, location.href);
    const switching = target.pathname !== current.pathname;
    if (switching && (!page.model || !target.pathname.endsWith("/equip/")))
        throw new Error();

    // QuickSwitcher returns ordinary page links. Each Equip page has its
    // own display endpoint, including fighters loaded by switcher search.
    const endpoint = switching
        ? new URL("display/", target)
        : new URL(page.displayHref, location.href);
    if (endpoint.origin !== location.origin) throw new Error();
    endpoint.search = target.search;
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
    if (!isEquipPage(data?.page)) throw new Error();
    const next = data.page;
    if (
        next.navigationKey !== page.navigationKey ||
        next.gangHref !== page.gangHref ||
        new URL(next.action, location.href).pathname !== target.pathname ||
        new URL(next.listingHref, location.href).pathname !== target.pathname ||
        new URL(next.displayHref, location.href).pathname !==
            endpoint.pathname ||
        !next.csrfToken ||
        !next.requestKey ||
        !next.recoveryKey ||
        (switching
            ? !next.model ||
              next.recoveryKey === page.recoveryKey ||
              new URL(next.commandHref, location.href).pathname !==
                  new URL("command/", target).pathname
            : !sameHolder(page, next))
    )
        throw new Error();
    return next;
}
