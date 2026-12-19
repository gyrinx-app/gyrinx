/** Keep the field names, without a second copy of the original rich text.
 * A reload may already show changes made in another tab.
 */
export function draftFields<T extends Record<string, string>>(
    before: T,
    typed: T,
) {
    const fields = new URLSearchParams();
    for (const key of Object.keys(before)) {
        fields.set(key, typed[key] === before[key] ? "unchanged" : "edited");
    }
    return fields;
}

/** Older recovery records have no comparison. Show the entire draft for review. */
export function reviewedDraft<T extends Record<string, string>>(
    saved: T,
    typed: T,
    fields: URLSearchParams,
) {
    const draft = { ...saved };
    for (const key of Object.keys(saved) as (keyof T & string)[]) {
        if (fields.get(key) !== "unchanged") draft[key] = typed[key];
    }
    return draft;
}
