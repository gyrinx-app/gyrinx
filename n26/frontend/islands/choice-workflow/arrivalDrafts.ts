import type { ChoiceWorkflowProps, ChoiceQuestion } from "./ChoiceWorkflow";

type ArrivalRecovery = {
    values: Record<string, string>;
    draftKey: string | null;
    blocked: boolean;
};

function arrivalDraftKey(
    base: string,
    values: URLSearchParams | Record<string, string>,
) {
    const value = (name: string) =>
        values instanceof URLSearchParams
            ? (values.get(name) ?? "")
            : (values[name] ?? "");
    let asks: unknown = value("asks");
    try {
        asks = JSON.parse(String(asks));
    } catch {
        /* Keep unsupported drafts separate for server validation. */
    }
    return `${base}:draft:${JSON.stringify([asks, value("next")])}`;
}

function stringMap(value: string | null): Record<string, string> | null {
    try {
        const parsed: unknown = JSON.parse(value ?? "null");
        return parsed &&
            typeof parsed === "object" &&
            !Array.isArray(parsed) &&
            Object.values(parsed).every((value) => typeof value === "string")
            ? (parsed as Record<string, string>)
            : null;
    } catch {
        return null;
    }
}

function questionState(question: ChoiceQuestion) {
    return JSON.stringify([
        question.chosen,
        question.settled,
        question.offer.groups
            .flatMap((group) => group.options)
            .filter((option) => option.current)
            .map((option) => option.key)
            .sort(),
    ]);
}

export function retainArrivalReturn(
    props: ChoiceWorkflowProps,
    nextUrl: string,
    intent: string,
) {
    const namespace = props.arrivalRecoveryKey;
    if (
        !namespace ||
        props.blocks !== undefined ||
        !["choose", "remove"].includes(intent)
    )
        return;
    try {
        const global = sessionStorage.getItem(namespace);
        if (
            global &&
            new URLSearchParams(global).get("__workflow_rejected") !== "1"
        )
            return;
        const marker = JSON.parse(
            sessionStorage.getItem(`${namespace}:nested`) ?? "null",
        ) as {
            draftKey?: unknown;
            picker?: unknown;
            question?: unknown;
        } | null;
        if (
            !marker ||
            typeof marker.draftKey !== "string" ||
            typeof marker.question !== "string" ||
            !marker.draftKey.startsWith(`${namespace}:draft:`) ||
            marker.picker !==
                new URL(props.action, window.location.href).pathname
        )
            return;
        const stored = sessionStorage.getItem(marker.draftKey);
        if (!stored) return;
        const retained = new URLSearchParams(stored);
        const target = new URL(nextUrl, window.location.href);
        const asks: unknown = JSON.parse(retained.get("asks") ?? "null");
        const returned = target.searchParams.getAll("ask");
        if (!Array.isArray(asks) || !asks.includes(marker.question)) return;
        // A confirmed nested answer wins even when it matches the starting state.
        const selected = stringMap(retained.get("selection")) ?? {};
        delete selected[marker.question];
        retained.set("selection", JSON.stringify(selected));
        sessionStorage.setItem(marker.draftKey, retained.toString());
        if (
            target.origin !== window.location.origin ||
            target.pathname !== retained.get("__arrival_path") ||
            target.searchParams.get("next") !== retained.get("next") ||
            !asks.every(
                (key) => typeof key === "string" && returned.includes(key),
            )
        )
            return;
        retained.set("asks", JSON.stringify(returned));
        const targetKey = arrivalDraftKey(namespace, retained);
        const existing = new URLSearchParams(
            sessionStorage.getItem(targetKey) ?? "",
        );
        for (const field of ["selection", "__arrival_baseline"])
            retained.set(
                field,
                JSON.stringify({
                    ...stringMap(existing.get(field)),
                    ...stringMap(retained.get(field)),
                }),
            );
        const merged = stringMap(retained.get("selection")) ?? {};
        delete merged[marker.question];
        retained.set("selection", JSON.stringify(merged));
        sessionStorage.setItem(targetKey, retained.toString());
        sessionStorage.removeItem(`${namespace}:nested`);
    } catch {
        // A confirmed save remains confirmed if passive storage is unavailable.
    }
}

export function prepareArrivalRecovery(
    props: ChoiceWorkflowProps,
): ArrivalRecovery {
    if (props.blocks === undefined)
        return { values: props.values, draftKey: null, blocked: false };
    const draftKey = arrivalDraftKey(props.recoveryKey, props.values);
    try {
        const global = sessionStorage.getItem(props.recoveryKey);
        if (global) {
            const retained = new URLSearchParams(global);
            if (retained.get("__workflow_rejected") !== "1")
                return { values: props.values, draftKey, blocked: false };
            // Unsent navigation drafts are stored separately from submitted commands.
            sessionStorage.setItem(
                arrivalDraftKey(props.recoveryKey, retained),
                global,
            );
            sessionStorage.removeItem(props.recoveryKey);
        }
        const stored = sessionStorage.getItem(draftKey);
        const retained = stored ? new URLSearchParams(stored) : null;
        const complete =
            retained &&
            Object.keys(props.values)
                .filter(
                    (name) =>
                        name !== "summary" && !name.startsWith("__choice_"),
                )
                .every((name) => retained.has(name));
        const values = { ...props.values };
        if (complete) {
            const selected = stringMap(retained.get("selection")) ?? {};
            const before = stringMap(retained.get("__choice_revision"));
            const now = stringMap(values.__choice_revision);
            const baseline = stringMap(retained.get("__arrival_baseline"));
            values.selection = JSON.stringify(
                Object.fromEntries(
                    props.blocks
                        .flatMap((block) => block.questions)
                        .filter(
                            (question) =>
                                question.key in selected &&
                                (!before ||
                                    before[question.key] ===
                                        now?.[question.key]) &&
                                question.offer.groups.some((group) =>
                                    group.options.some(
                                        (option) =>
                                            option.key ===
                                            selected[question.key],
                                    ),
                                ) &&
                                (baseline
                                    ? baseline[question.key] ===
                                      questionState(question)
                                    : !question.chosen &&
                                      !question.settled &&
                                      !question.offer.groups.some((group) =>
                                          group.options.some(
                                              (option) => option.current,
                                          ),
                                      )),
                        )
                        .map((question) => [
                            question.key,
                            selected[question.key],
                        ]),
                ),
            );
        }
        return { values, draftKey, blocked: false };
    } catch {
        return { values: props.values, draftKey, blocked: true };
    }
}

export function holdAnswers(
    props: ChoiceWorkflowProps,
    values: Record<string, string>,
    nested?: { url: string; question: string },
) {
    if (!props.blocks) return;
    const key = arrivalDraftKey(props.recoveryKey, values);
    const retained = new URLSearchParams(values);
    retained.set("__workflow_rejected", "1");
    retained.set(
        "__arrival_baseline",
        JSON.stringify(
            Object.fromEntries(
                props.blocks
                    .flatMap((block) => block.questions)
                    .map((q) => [q.key, questionState(q)]),
            ),
        ),
    );
    retained.set(
        "__arrival_path",
        new URL(props.action, location.href).pathname,
    );
    sessionStorage.setItem(key, retained.toString());
    if (nested)
        sessionStorage.setItem(
            props.recoveryKey + ":nested",
            JSON.stringify({
                draftKey: key,
                question: nested.question,
                picker: new URL(nested.url, location.href).pathname,
            }),
        );
}

export function keepSiblings(
    props: ChoiceWorkflowProps,
    values: Record<string, string>,
    nextUrl: string,
) {
    try {
        const target = new URL(nextUrl, location.href);
        if (
            target.origin !== location.origin ||
            target.pathname !== new URL(props.action, location.href).pathname ||
            target.searchParams.get("next") !== values.next
        )
            return;
        const next = target.searchParams.getAll("ask");
        holdAnswers(props, values);
        if (next.length)
            holdAnswers(props, { ...values, asks: JSON.stringify(next) });
    } catch {
        // A failed draft write cannot make a confirmed pick uncertain.
    }
}
