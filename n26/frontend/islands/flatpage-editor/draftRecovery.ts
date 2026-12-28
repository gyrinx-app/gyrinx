import type { DocumentBody, DraftSave, EditorProps } from "./draftClient";

/** The retry must finish the original save before sending any later typing.
 * Recovery values only go back through the server's document validation.
 * Never treat browser storage as Plate input, HTML or a request URL. */
export type Interrupted = { request: DraftSave; later?: DocumentBody };
const lifetime = 24 * 60 * 60 * 1000;

function documentShape(value: unknown): value is DocumentBody {
    return (
        !!value &&
        typeof value === "object" &&
        "title" in value &&
        typeof value.title === "string" &&
        "blocks" in value &&
        Array.isArray(value.blocks)
    );
}

function saveShape(value: unknown): value is DraftSave {
    return (
        documentShape(value) &&
        "version" in value &&
        typeof value.version === "string" &&
        "draftVersion" in value &&
        typeof value.draftVersion === "number" &&
        Number.isSafeInteger(value.draftVersion) &&
        value.draftVersion >= 0
    );
}

export function recover(key: string): Interrupted | undefined {
    try {
        const raw = sessionStorage.getItem(key);
        if (!raw) return;
        const { time, request, later } = JSON.parse(raw);
        if (
            Number.isFinite(time) &&
            time <= Date.now() &&
            Date.now() - time < lifetime &&
            saveShape(request) &&
            (later === undefined || documentShape(later))
        )
            return { request, later };
        sessionStorage.removeItem(key);
    } catch {
        // Drop malformed JSON if storage is available. A blocked storage
        // area must not prevent writing to the server.
        retain(key);
    }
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

/** Plain text for copying into another tab, including custom block fields.
 * A retained document is untrusted. Only read string fields, never markup. */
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
