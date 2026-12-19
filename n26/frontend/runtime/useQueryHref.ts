import { useSyncExternalStore } from "react";

export const QUERY_CHANGE = "n26:query-change";

function subscribe(update: () => void) {
    window.addEventListener("popstate", update);
    window.addEventListener(QUERY_CHANGE, update);
    return () => {
        window.removeEventListener("popstate", update);
        window.removeEventListener(QUERY_CHANGE, update);
    };
}

const ignoreChanges = () => () => {};
const searchString = () => window.location.search;

export function useQuerySearch(enabled = true) {
    // A choice can change as a result mounts. React rechecks the URL after
    // subscribing so a link cannot miss that first change.
    return useSyncExternalStore(
        enabled ? subscribe : ignoreChanges,
        searchString,
    );
}

export function useQueryHref(href: string, keys: string[] = []) {
    const search = useQuerySearch(keys.length > 0);
    if (!keys.length) return href;
    const url = new URL(href, window.location.href);
    if (url.origin !== window.location.origin) return href;
    const current = new URLSearchParams(search);
    for (const key of keys) {
        url.searchParams.delete(key);
        for (const value of current.getAll(key))
            url.searchParams.append(key, value);
    }
    return url.pathname + url.search + url.hash;
}
