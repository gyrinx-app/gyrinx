import type { QuickSwitcherProps } from "../../ui";
import type { Block } from "./blocks";
import { CommandError } from "../../http/command";

export type Proposal = {
    path: string;
    audience: string;
    groups: number[];
};
export type Version = { version: string; draftVersion: number };
export type Saved = {
    draftVersion: number;
    savedAt: string | null;
    savedBy: string | null;
};
export type Cover = { src: string; alt: string };
export function isCover(value: unknown): value is Cover {
    return (
        !!value &&
        typeof value === "object" &&
        "src" in value &&
        typeof value.src === "string" &&
        "alt" in value &&
        typeof value.alt === "string"
    );
}
export type EntryDetails = {
    date: string;
    tags: string[];
    flairs: { text: string; colour: string; active: boolean; pulse: boolean }[];
};
export type ChangelogOptions = {
    tags: { id: string; name: string }[];
    colours: { value: string; label: string }[];
};
export type DocumentBody<B = Block> = {
    title: string;
    blocks: B[];
    details?: EntryDetails;
    cover?: Cover | null;
};
export type SavePayload = Version &
    DocumentBody<unknown> & { proposal?: Proposal };
export type Snapshot = {
    number: number;
    title: string;
    created: string;
    author: string;
};
export type Revision = Snapshot & { kind: "revision" | "snapshot" };
export type History = { published: Snapshot[]; checkpoints: Snapshot[] };
export type Preview = {
    html: string;
    body: string;
    cover?: Cover | null;
    revision?: Revision;
};
export type PageItem = QuickSwitcherProps["items"][number] & {
    access?: string;
    draft?: "new" | "changed";
    draftTitle?: string;
};
type Write = "save" | "restore" | "review" | "publish" | "discard";
export type EditorProps = DocumentBody &
    Version &
    Saved & {
        changelog?: ChangelogOptions;
        canPublish: boolean;
        needsReview: boolean;
        discarded: boolean;
        liveTitle: string;
        creating: boolean;
        proposal?: Proposal;
        groups?: { id: number; name: string; member: boolean }[];
        pages?: PageItem[];
        url: string;
        csrfToken: string;
        recoveryKey: string;
        previousRecoveryKey?: string;
        resume?: string;
        endpoints: Record<
            Write | "preview" | "history" | "edit" | "upload" | "list",
            string
        >;
    };

function invalidResponse(): never {
    throw new CommandError(
        "The server did not confirm the change. Check the latest copy before trying again.",
        "unknown",
    );
}

async function request(
    props: EditorProps,
    action: Write | "preview" | "history",
    payload?: object,
) {
    const response = await fetch(props.endpoints[action], {
        method: payload ? "POST" : "GET",
        credentials: "same-origin",
        redirect: "manual",
        signal: AbortSignal.timeout(30_000),
        headers: {
            Accept: "application/json",
            ...(payload && {
                "Content-Type": "application/json",
                "X-CSRFToken": props.csrfToken,
            }),
        },
        body: payload && JSON.stringify(payload),
    });
    if (
        response.type === "opaqueredirect" ||
        response.status === 403 ||
        response.status === 401
    )
        throw new CommandError(
            "Check your sign-in and permissions. Your edits are still here.",
            "rejected",
            response.type === "opaqueredirect" ? 401 : response.status,
        );
    if (response.status === 404)
        throw new CommandError(
            props.changelog
                ? "This entry is no longer available. Check Changelog before continuing."
                : "This page is no longer available. Check Pages before continuing.",
            "rejected",
            404,
        );
    if (response.status === 409)
        throw new CommandError(
            props.changelog
                ? "This entry has changed."
                : "This page has changed.",
            "rejected",
            409,
        );
    if (
        response.status >= 500 ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        invalidResponse();
    const data = await response.json();
    if (!data || typeof data !== "object" || Array.isArray(data))
        invalidResponse();
    if (!response.ok)
        throw new CommandError(
            typeof data.error === "string"
                ? data.error
                : "Check your changes and try again.",
            "rejected",
            response.status,
        );
    return data as Record<string, unknown>;
}

export async function saveDraft(
    props: EditorProps,
    payload: SavePayload,
): Promise<Saved> {
    const { draftVersion, savedAt, savedBy } = await request(
        props,
        "save",
        payload,
    );
    if (
        (draftVersion !== payload.draftVersion + 1 &&
            (draftVersion !== payload.draftVersion || draftVersion === 0)) ||
        typeof savedBy !== "string" ||
        typeof savedAt !== "string" ||
        Number.isNaN(Date.parse(savedAt))
    )
        invalidResponse();
    return { draftVersion, savedBy, savedAt };
}

export type DraftCommand =
    | { action: "publish" | "review" | "discard" }
    | { action: "restore"; revision: Revision };

type SavedVersion = Version & {
    title?: never;
    blocks?: never;
    cover?: never;
    proposal?: never;
    details?: never;
};

export async function changePage(
    props: EditorProps,
    command: DraftCommand,
    { version, draftVersion }: SavedVersion,
) {
    const current = { version, draftVersion };
    const result = await request(
        props,
        command.action,
        command.action === "restore"
            ? { ...current, [command.revision.kind]: command.revision.number }
            : current,
    );
    if (command.action === "restore") {
        if (result.draftVersion !== draftVersion + 1) invalidResponse();
        return props.endpoints.edit;
    }
    const path = result.edit;
    if (
        typeof path !== "string" ||
        !path.startsWith(props.endpoints.list) ||
        new URL(path, location.href).origin !== location.origin
    )
        invalidResponse();
    return path;
}

export async function readPreview(
    props: EditorProps,
    version: Version,
    source: Revision | DocumentBody,
): Promise<Preview> {
    const revision = "kind" in source ? source : undefined;
    const { html, body, cover } = await request(props, "preview", {
        ...version,
        ...(revision ? { [revision.kind]: revision.number } : source),
        ...(document.documentElement.classList.contains("dark") && {
            dark: true,
        }),
    });
    if (typeof html !== "string" || typeof body !== "string") invalidResponse();
    if (cover != null && !isCover(cover)) invalidResponse();
    return { html, body, cover, revision };
}

function snapshots(rows: unknown): rows is Snapshot[] {
    return (
        Array.isArray(rows) &&
        rows.every(
            (row) =>
                row &&
                Number.isSafeInteger(row.number) &&
                typeof row.title === "string" &&
                typeof row.author === "string" &&
                typeof row.created === "string" &&
                !Number.isNaN(Date.parse(row.created)),
        )
    );
}
export async function readHistory(props: EditorProps): Promise<History> {
    const { published, checkpoints } = await request(props, "history");
    if (!snapshots(published) || !snapshots(checkpoints)) invalidResponse();
    return { published, checkpoints };
}
