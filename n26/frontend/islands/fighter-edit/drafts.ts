import type { EditSection } from "./types";

export type EditorDraft = {
    text: Partial<Record<"notes" | "lore", string>>;
    stats: Record<string, string>;
    picks: Record<string, Map<string, boolean>>;
    revisions: Partial<Record<EditSection, string>>;
};

export function emptyDraft(): EditorDraft {
    return { text: {}, stats: {}, picks: {}, revisions: {} };
}
