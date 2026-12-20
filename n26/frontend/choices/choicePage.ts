import { fieldErrors } from "../http/command";
import type {
    ChoiceOffer,
    ChoiceWorkflowProps as Page,
} from "./ChoiceWorkflow";

function validOffer(offer: ChoiceOffer | null) {
    return (
        !!offer &&
        typeof offer.label === "string" &&
        typeof offer.takesSeveral === "boolean" &&
        typeof offer.empty === "boolean" &&
        Array.isArray(offer.groups) &&
        offer.groups.every(
            (group) =>
                typeof group.name === "string" &&
                typeof group.caption === "string" &&
                Array.isArray(group.options) &&
                group.options.every(
                    (option) =>
                        [
                            option.key,
                            option.name,
                            option.band,
                            option.remark,
                            option.summary,
                            option.control,
                        ].every((item) => typeof item === "string") &&
                        typeof option.current === "boolean" &&
                        typeof option.rating === "number" &&
                        (option.removalRating === null ||
                            typeof option.removalRating === "number"),
                ),
        )
    );
}

function display(value: unknown, requestKey: string): value is Page {
    if (!value || typeof value !== "object" || Array.isArray(value))
        return false;
    const page = value as Page;
    const strings = (row: unknown): row is Record<string, string> =>
        !!row &&
        typeof row === "object" &&
        !Array.isArray(row) &&
        Object.values(row).every((item) => typeof item === "string");
    const roll = page.roll;
    const validRoll =
        roll === null ||
        (!!roll &&
            typeof roll.key === "string" &&
            typeof roll.total === "number" &&
            typeof roll.dice === "string" &&
            Array.isArray(roll.faces) &&
            roll.faces.every((face) => typeof face === "number") &&
            Array.isArray(roll.landed) &&
            roll.landed.every((name) => typeof name === "string") &&
            typeof roll.entered === "boolean" &&
            typeof roll.applied === "string" &&
            typeof roll.threshold === "boolean" &&
            (roll.add === null ||
                (!!roll.add &&
                    typeof roll.add.key === "string" &&
                    typeof roll.add.name === "string")));
    const table = page.rollTable;
    const validTable =
        table === null ||
        (!!table &&
            typeof table.dice === "string" &&
            typeof table.lowest === "number" &&
            typeof table.highest === "number");
    return (
        validRoll &&
        validTable &&
        page.terminal === false &&
        [page.title, page.lead, page.gangName, page.gangHref, page.back].every(
            (item) => typeof item === "string",
        ) &&
        strings(page.values) &&
        !!page.values.request_key &&
        page.values.request_key !== requestKey &&
        typeof page.csrfToken === "string" &&
        !!page.csrfToken &&
        typeof page.recoveryHref === "string" &&
        typeof page.signInHref === "string" &&
        fieldErrors(page.errors) &&
        Array.isArray(page.messages) &&
        page.messages.every(
            (message) =>
                typeof message.text === "string" &&
                ["success", "error", "warning", "info"].includes(message.tone),
        )
    );
}

export function isDialogPage(
    value: unknown,
    current: Page,
    requestKey: string,
): value is Page {
    return (
        display(value, requestKey) &&
        value.blocks === undefined &&
        !value.recoveryOnly &&
        value.dialog === true &&
        value.action === current.action &&
        value.commandHref === current.commandHref &&
        value.recoveryKey === current.recoveryKey &&
        Object.keys(current.values).every((key) => key in value.values) &&
        validOffer(value.offer)
    );
}

export function localUrl(href: string) {
    const target = new URL(href, location.href);
    if (
        !href ||
        target.origin !== location.origin ||
        target.username ||
        target.password
    )
        throw new Error();
    return target;
}

export function choicePath(target: URL, gangHref: string) {
    const gang = localUrl(gangHref).pathname;
    return (
        target.origin === location.origin &&
        target.pathname.startsWith(gang) &&
        /^(next|choose\/[^/]+)\/$/.test(target.pathname.slice(gang.length)) &&
        !target.searchParams.has("display")
    );
}

type Source = Pick<Page, "gangHref" | "values">;

function sameTask(page: Page, current: Source, target: URL) {
    const scope = current.values.__choice_scope;
    if (
        !scope ||
        page.values.__choice_scope !== scope ||
        page.gangHref !== current.gangHref ||
        page.dialog !== false ||
        typeof page.recoveryOnly !== "boolean" ||
        typeof page.owner?.name !== "string" ||
        (page.switcher !== null && !Array.isArray(page.switcher?.items)) ||
        localUrl(page.action).pathname !== target.pathname ||
        localUrl(page.recoveryHref).pathname !== target.pathname ||
        localUrl(page.commandHref).pathname !== target.pathname + "command/"
    )
        return false;
    localUrl(page.back);
    localUrl(page.signInHref);
    if (page.skipHref) localUrl(page.skipHref);
    if (typeof page.values.__choice_revision !== "string") return false;
    const namespace = "n26-arrivals:" + scope;
    if (target.pathname === localUrl(page.gangHref).pathname + "next/") {
        const asks = target.searchParams.getAll("ask");
        return (
            page.recoveryKey === namespace &&
            page.offer === null &&
            page.roll === null &&
            page.rollTable === null &&
            page.values.next === page.back &&
            page.back === (target.searchParams.get("next") || page.gangHref) &&
            JSON.stringify(JSON.parse(page.values.asks)) ===
                JSON.stringify(asks) &&
            typeof page.values.selection === "string" &&
            Array.isArray(page.blocks) &&
            (page.blocks.length > 0 || page.recoveryOnly) &&
            page.blocks.every(
                (block) =>
                    typeof block.heading === "string" &&
                    typeof block.description === "string" &&
                    typeof block.skippable === "boolean" &&
                    Array.isArray(block.questions) &&
                    block.questions.every(
                        (q) =>
                            asks.includes(q.key) &&
                            typeof q.label === "string" &&
                            typeof q.bearer === "string" &&
                            (q.chosen === null ||
                                typeof q.chosen === "string") &&
                            typeof q.settled === "boolean" &&
                            typeof q.rollHref === "string" &&
                            validOffer(q.offer),
                    ),
            )
        );
    }
    const slot = decodeURIComponent(target.pathname.split("/").at(-2)!);
    return (
        page.recoveryKey === "n26-choice:" + scope + ":" + slot &&
        page.arrivalRecoveryKey === namespace &&
        page.blocks === undefined &&
        page.values.returning === (target.searchParams.get("return") ?? "") &&
        page.values.__choice_command === page.commandHref &&
        (page.roll?.key ?? "") === (target.searchParams.get("roll") ?? "") &&
        (page.recoveryOnly ? page.offer === null : validOffer(page.offer))
    );
}

export class SignInRequired extends Error {}

export async function readChoice(
    target: URL,
    current: Source,
    signal: AbortSignal,
): Promise<Page | URL> {
    const response = await fetch(target.href, {
        method: "GET",
        credentials: "same-origin",
        cache: "no-store",
        redirect: "manual",
        headers: { Accept: "application/json" },
        signal,
    });
    if (response.type === "opaqueredirect" || response.status === 401)
        throw new SignInRequired();
    if (
        response.status !== 200 ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error();
    const { page, nextUrl } = await response.json();
    if (typeof nextUrl === "string" && !page) return localUrl(nextUrl);
    if (
        !display(page, current.values.request_key) ||
        !sameTask(page, current, target)
    )
        throw new Error();
    return page;
}
