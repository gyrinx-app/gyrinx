import type { MouseEvent } from "react";
import type { PostBattleProps } from "./types";
import type { PostBattleReceiptProps } from "./PostBattleReceipt";
import { displayResponse, receiptResponse } from "./displayResponse";

export type ReportPage = PostBattleProps | PostBattleReceiptProps;

export function followReportLink(
    event: MouseEvent<HTMLAnchorElement>,
    navigate?: (href: string) => void,
) {
    if (
        !navigate ||
        event.defaultPrevented ||
        event.button !== 0 ||
        event.altKey ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey
    )
        return;
    event.preventDefault();
    navigate(event.currentTarget.pathname);
}

export function address(page: ReportPage) {
    return "action" in page
        ? page.action
        : page.receiptHref + page.sequence + "/";
}

export function reportTarget(page: ReportPage, href: string) {
    const editor = "action" in page ? page.action : page.editorHref;
    return (
        href === editor ||
        href === page.receiptHref ||
        (href.startsWith(page.receiptHref) &&
            /^[1-9]\d*\/$/.test(href.slice(page.receiptHref.length)))
    );
}

export async function readReport(
    page: ReportPage,
    href: string,
    signal: AbortSignal,
): Promise<ReportPage> {
    if (!reportTarget(page, href)) throw new Error();
    const response = await fetch(href, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
        cache: "no-store",
        redirect: "error",
        signal,
    });
    if (
        !response.ok ||
        !response.headers.get("content-type")?.includes("application/json")
    )
        throw new Error();
    const next = (await response.json()) as ReportPage | null;
    if (
        !next ||
        next.reportId !== page.reportId ||
        next.receiptHref !== page.receiptHref ||
        next.recoveryKey !== page.recoveryKey
    )
        throw new Error();
    const editor = "action" in page ? page.action : page.editorHref;
    if (
        href === editor &&
        "action" in next &&
        next.action === editor &&
        next.commandHref === editor + "command/" &&
        typeof next.pageTitle === "string" &&
        !!next.csrfToken &&
        Array.isArray(next.messages) &&
        displayResponse(next) &&
        !next.applied
    )
        return next;
    if (
        !receiptResponse(next) ||
        !Number.isInteger(next.sequence) ||
        next.sequence < 1 ||
        next.sequence > next.latestSequence ||
        (href !== next.receiptHref &&
            href !== editor &&
            href !== address(next)) ||
        !next.revisions.some(
            (item) => item.current && item.sequence === next.sequence,
        ) ||
        next.revisions.some(
            (item) =>
                !item.current &&
                item.href !== next.receiptHref + item.sequence + "/",
        )
    )
        throw new Error();
    const action = next.correction;
    if (
        action &&
        (next.sequence !== next.latestSequence ||
            !next.csrfToken ||
            next.editorHref + "receipt/" !== next.receiptHref ||
            typeof action.generation !== "string" ||
            !action.generation ||
            (action.kind === "continue"
                ? action.href !== next.editorHref
                : action.kind !== "correct" ||
                  action.href !== next.editorHref + "correct/"))
    )
        throw new Error();
    return next;
}
