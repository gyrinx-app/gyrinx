import type {
    DocumentBody,
    EditorProps,
    Proposal,
    SavePayload,
} from "./draftClient";

type RecoveredDocument = DocumentBody<unknown>;
export type Interrupted = {
    request: SavePayload;
    later?: RecoveredDocument;
    compareOnly?: boolean;
};
export type Recovery = {
    key: string;
    work: Interrupted;
    source: "current" | "reload" | "published" | "back";
};
const lifetime = 24 * 60 * 60 * 1000;

function documentShape(value: unknown): value is RecoveredDocument {
    return (
        !!value &&
        typeof value === "object" &&
        "title" in value &&
        typeof value.title === "string" &&
        "blocks" in value &&
        Array.isArray(value.blocks)
    );
}

function proposalShape(value: unknown): value is Proposal {
    return (
        !!value &&
        typeof value === "object" &&
        "path" in value &&
        typeof value.path === "string" &&
        "audience" in value &&
        typeof value.audience === "string" &&
        "groups" in value &&
        Array.isArray(value.groups) &&
        value.groups.every(Number.isSafeInteger)
    );
}

function recoveredSave(value: unknown): SavePayload | undefined {
    if (
        !documentShape(value) ||
        !("version" in value) ||
        typeof value.version !== "string" ||
        !("draftVersion" in value) ||
        typeof value.draftVersion !== "number" ||
        !Number.isSafeInteger(value.draftVersion) ||
        value.draftVersion < 0
    )
        return;
    const { version, draftVersion, title, blocks } = value;
    const request = { version, draftVersion, title, blocks };
    if (!("proposal" in value)) return request;
    if (!proposalShape(value.proposal)) return;
    const { path, audience, groups } = value.proposal;
    return { ...request, proposal: { path, audience, groups } };
}

export function recover(key: string): Interrupted | undefined {
    try {
        const raw = sessionStorage.getItem(key);
        if (!raw) return;
        const { time, request, later, compareOnly } = JSON.parse(raw);
        const original = recoveredSave(request);
        const age = Date.now() - time;
        if (
            Number.isFinite(time) &&
            age >= 0 &&
            age < lifetime &&
            original &&
            (later === undefined || documentShape(later))
        )
            return {
                request: original,
                later,
                ...(compareOnly && { compareOnly: true }),
            };
        sessionStorage.removeItem(key);
    } catch {
        retain(key);
    }
}

export function storedRecovery({
    recoveryKey,
    previousRecoveryKey,
}: EditorProps): Recovery | undefined {
    const current = recover(recoveryKey);
    if (current) return { key: recoveryKey, work: current, source: "reload" };
    if (!previousRecoveryKey) return;
    const draft = recover(previousRecoveryKey);
    if (draft)
        return { key: previousRecoveryKey, work: draft, source: "published" };
}

export function retain(key: string, work?: Interrupted) {
    try {
        if (work)
            sessionStorage.setItem(
                key,
                JSON.stringify({ time: Date.now(), ...work }),
            );
        else sessionStorage.removeItem(key);
        return true;
    } catch {
        return false;
    }
}

export function recoveryText(
    { request, later }: Interrupted,
    groups: EditorProps["groups"] = [],
) {
    const { title, blocks } = later ?? request;
    function text(value: unknown, depth = 0): string {
        if (!value || typeof value !== "object" || depth > 24) return "";
        const node = value as Record<string, unknown>;
        if (typeof node.text === "string") return node.text;
        const body = Array.isArray(node.children)
            ? node.children
                  .map((child) => text(child, depth + 1))
                  .join(node.type === "ol" || node.type === "ul" ? "\n" : "")
            : "";
        return [
            node.eyebrow,
            node.label,
            body,
            node.detail,
            ...(Array.isArray(node.items) ? node.items.flat() : []),
            node.recipient,
            node.action,
            node.alt,
            node.caption,
            node.href,
            node.url,
            node.src,
            node.reason,
        ]
            .filter((v) => typeof v === "string" && v)
            .join("\n");
    }
    const proposal = request.proposal;
    const audience =
        proposal?.audience === "public"
            ? "Everyone"
            : proposal?.audience === "signed-in"
              ? "Signed-in users"
              : proposal?.audience === "groups"
                ? groups
                      .filter(
                          (group) =>
                              Array.isArray(proposal.groups) &&
                              proposal.groups.includes(group.id),
                      )
                      .map((group) => group.name)
                      .join(", ") || "Selected groups"
                : "";
    return [
        title,
        proposal?.path,
        audience,
        ...blocks.map((block) => text(block)),
    ]
        .filter((v) => typeof v === "string" && v)
        .join("\n\n");
}
