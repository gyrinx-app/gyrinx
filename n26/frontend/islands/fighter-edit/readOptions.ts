import { SignInRequired } from "../../equipment/equipmentRead";
import { isModelScreen } from "../../ui";
import type { ModelOptionsProps } from "./ModelOptions";

function local(href: unknown) {
    return (
        typeof href === "string" &&
        !!href &&
        new URL(href, location.href).origin === location.origin
    );
}

type Source = Pick<ModelOptionsProps, "navigationKey" | "gangHref"> & {
    previousKey?: string;
};

// A response with the wrong fighter or credentials must never replace the
// active form, even when the same user has several fighters with the same name.
function matches(
    data: unknown,
    page: Source,
    href: string,
): data is ModelOptionsProps {
    if (!isModelScreen(data)) return false;
    const next = data as ModelOptionsProps;
    const { values, figures, modelKey } = next;
    const [scope, actor, gang] = page.navigationKey.split(":");
    if (
        next.action !== href ||
        scope !== "equip" ||
        !actor ||
        !gang ||
        next.navigationKey !== page.navigationKey ||
        !href.endsWith("/" + modelKey + "/options/") ||
        next.commandHref !== href + "command/" ||
        !local(next.signInHref) ||
        !local(next.recoveryHref) ||
        next.gangHref !== page.gangHref ||
        values?.gang !== gang ||
        typeof modelKey !== "string" ||
        !modelKey ||
        data.card.stored.id !== modelKey ||
        data.switcher.current !== href ||
        next.recoveryKey !== `model-options:${actor}:${gang}:${modelKey}` ||
        next.recoveryOnly ||
        next.removed ||
        next.conflict ||
        typeof next.owner?.name !== "string" ||
        typeof next.gangName !== "string" ||
        typeof next.csrfToken !== "string" ||
        !next.csrfToken ||
        typeof values.snapshot !== "string" ||
        !values.snapshot ||
        typeof values.request_key !== "string" ||
        !values.request_key ||
        values.request_key === page.previousKey ||
        typeof values.selection_label !== "string" ||
        typeof values.selection !== "string" ||
        !next.errors ||
        Object.keys(next.errors).length ||
        !Array.isArray(next.messages) ||
        next.messages.length
    )
        return false;
    if (
        !figures ||
        !Array.isArray(figures.items) ||
        !figures.items.every(
            (item) =>
                typeof item.label === "string" &&
                typeof item.short === "string" &&
                typeof item.value === "string" &&
                (!item.href || local(item.href)),
        ) ||
        !Number.isFinite(figures.roster?.count) ||
        !Number.isFinite(figures.roster.rating) ||
        !Array.isArray(figures.roster.groups) ||
        !figures.roster.groups.every(
            (group) =>
                typeof group.profile === "string" &&
                typeof group.category === "string" &&
                Number.isFinite(group.count),
        ) ||
        !Array.isArray(figures.roster.models) ||
        !figures.roster.models.every(
            (model) =>
                typeof model.name === "string" && Number.isFinite(model.rating),
        )
    )
        return false;
    const selection: unknown = JSON.parse(values.selection);
    if (!Array.isArray(selection) || !Array.isArray(next.groups)) return false;
    const chosen: string[] = [];
    for (const group of next.groups) {
        if (
            typeof group.key !== "string" ||
            typeof group.visible !== "boolean" ||
            !["one", "one-or-none", "any"].includes(group.choose) ||
            !Array.isArray(group.options)
        )
            return false;
        for (const option of group.options) {
            if (
                typeof option.key !== "string" ||
                typeof option.name !== "string" ||
                !Number.isFinite(option.price) ||
                typeof option.checked !== "boolean"
            )
                return false;
            if (group.visible && option.checked) chosen.push(option.key);
        }
    }
    return (
        chosen.length === selection.length &&
        chosen.every((key, i) => key === selection[i])
    );
}

export async function readOptions(
    page: Source,
    href: string,
    signal: AbortSignal,
) {
    if (!local(href)) throw new Error();
    const response = await fetch(href, {
        method: "GET",
        headers: { Accept: "application/json" },
        cache: "no-store",
        credentials: "same-origin",
        redirect: "manual",
        signal,
    });
    if (response.type === "opaqueredirect" || response.status === 401)
        throw new SignInRequired();
    if (
        response.status !== 200 ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error();
    const data: unknown = await response.json();
    if (!matches(data, page, href)) throw new Error();
    return data;
}
