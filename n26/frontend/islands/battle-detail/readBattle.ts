import type { BattleEditorProps } from "./BattleEditor";
import { currentPage, type BattlePage } from "./battle";

export type BattleScreen = BattlePage | BattleEditorProps;
export type BattleReceipt = {
    nextUrl: string;
    editorKey: string;
    detailKey: string;
    version: number;
    requestKey: string;
    replayed: boolean;
    message: string;
};
export type BattleTarget = {
    href: string;
    recoveryKey: string;
    revision: number;
    editHref: string;
    editorKey: string;
};

export function savedBattle(
    data: Record<string, unknown>,
    editor: BattleEditorProps,
    key: string,
): data is Record<string, unknown> & BattleReceipt {
    return (
        data.requestKey === key &&
        data.editorKey === editor.recoveryKey &&
        typeof data.detailKey === "string" &&
        !!data.detailKey &&
        typeof data.nextUrl === "string" &&
        data.nextUrl.startsWith(editor.campaignHref) &&
        new URL(data.nextUrl, location.href).pathname === data.nextUrl &&
        (!editor.editing ||
            (data.nextUrl === editor.back &&
                data.detailKey === editor.detailKey)) &&
        typeof data.version === "number" &&
        Number.isInteger(data.version) &&
        data.version >= 0 &&
        typeof data.replayed === "boolean" &&
        typeof data.message === "string" &&
        !!data.message
    );
}

function isEditor(
    data: unknown,
    target: BattleTarget,
): data is BattleEditorProps {
    const editor = data as BattleEditorProps | null;
    return (
        !!editor &&
        editor.editing === true &&
        editor.action === target.editHref &&
        editor.recoveryKey === target.editorKey &&
        editor.back === target.href &&
        editor.detailKey === target.recoveryKey &&
        typeof editor.csrfToken === "string" &&
        !!editor.csrfToken &&
        editor.commandHref === target.editHref + "save/" &&
        typeof editor.campaignName === "string" &&
        typeof editor.campaignHref === "string" &&
        !!editor.campaignHref &&
        target.href.startsWith(editor.campaignHref) &&
        typeof editor.archived === "boolean" &&
        typeof editor.pageTitle === "string" &&
        typeof editor.heading === "string" &&
        typeof editor.values?.request_key === "string" &&
        !!editor.values.request_key &&
        typeof editor.values.revision === "string" &&
        Number.isInteger(Number(editor.values.revision)) &&
        Number(editor.values.revision) >= target.revision &&
        ["gangs", "winners", "date", "result", "scenario"].every(
            (key) => typeof editor.values[key] === "string",
        ) &&
        ["gangs", "winners", "result"].every((key) => editor.choices?.[key]) &&
        Object.values(editor.choices).every(
            (items) =>
                Array.isArray(items) &&
                items.every(
                    (item) =>
                        typeof item?.value === "string" &&
                        typeof item.label === "string",
                ),
        ) &&
        !!editor.labels &&
        !!editor.errors &&
        editor.scenario === null &&
        (!editor.cycles ||
            (Array.isArray(editor.cycles.choices) &&
                editor.cycles.choices.every(
                    (choice) =>
                        choice?.value && typeof choice.label === "string",
                )))
    );
}

export async function readBattle(
    target: BattleTarget,
    edit: boolean,
    signal: AbortSignal,
): Promise<BattleScreen> {
    const response = await fetch(edit ? target.editHref : target.href, {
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
    const data: unknown = await response.json();
    if (edit) {
        if (isEditor(data, target)) return data;
    } else if (
        currentPage(data, target) &&
        data.task === "" &&
        typeof data.editorKey === "string" &&
        (data.editorKey
            ? data.editHref === target.href + "edit/"
            : data.editHref === "")
    )
        return data;
    throw new Error();
}
