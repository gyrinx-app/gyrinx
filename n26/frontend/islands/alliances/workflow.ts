import { useEffect, useMemo, useState } from "react";
import { fieldErrors } from "../../http/command";
import { isModelPreview } from "../../ui";
import type {
    AllianceProps,
    Ally,
    Choices,
    Draft,
    Fighter,
    Question,
    Review,
} from "./types";

export function money(credits: number) {
    return credits.toLocaleString("en-GB") + "¢";
}

export function equipmentChoices(fighter: Fighter) {
    return fighter.groups.filter((group) => group.offersChoice);
}

export function fighterName(fighter: Fighter, group: Fighter[]) {
    const repeated = group.some(
        (other) =>
            other.line === fighter.line && other.ordinal !== fighter.ordinal,
    );
    return repeated ? fighter.name + " " + fighter.ordinal : fighter.name;
}

export function choiceNames(questions: Question[], choices: Choices) {
    return questions.flatMap((question) =>
        question.options.flatMap((option) => {
            const count = choices[question.key]?.filter(
                (key) => key === option.key,
            ).length;
            if (!count) return [];
            return [count > 1 ? `${count} × ${option.label}` : option.label];
        }),
    );
}

export function choose(
    questions: Question[],
    values: Choices,
    key: string,
    selected: string[],
) {
    const next = { ...values, [key]: selected };
    // A selection for the previous recipient must never follow a new one.
    for (const question of questions) {
        if (question.target_key === key) delete next[question.key];
    }
    return next;
}

function emptyDraft(ally: Ally): Draft {
    return {
        choices: {},
        members: ally.fighters.map(({ line, ordinal, groups }) => ({
            line,
            ordinal,
            options: groups.flatMap((group) =>
                group.options
                    .filter((option) => option.key && option.default)
                    .map((option) => option.key),
            ),
        })),
    };
}

function draftPrefix(
    props: AllianceProps,
    scope = props.active?.id ?? "offer",
) {
    return [props.recoveryKey, "draft", scope, ""].join(":");
}

export function discardDrafts(props: AllianceProps, scope?: string) {
    const prefix = draftPrefix(props, scope);
    try {
        for (const key of Object.keys(sessionStorage)) {
            if (key.startsWith(prefix)) sessionStorage.removeItem(key);
        }
    } catch {
        // An unavailable draft cannot prevent leaving this page.
    }
}

function strings(value: unknown): value is string[] {
    return (
        Array.isArray(value) && value.every((key) => typeof key === "string")
    );
}

function object(value: unknown): value is Record<string, unknown> {
    return value !== null && typeof value === "object" && !Array.isArray(value);
}

function restore(props: AllianceProps, ally: Ally): Draft {
    try {
        const draft: unknown = JSON.parse(
            sessionStorage.getItem(draftPrefix(props) + ally.key) ?? "null",
        );
        if (
            object(draft) &&
            object(draft.choices) &&
            Object.values(draft.choices).every(strings) &&
            Array.isArray(draft.members) &&
            draft.members.length === ally.fighters.length &&
            draft.members.every((member, index) => {
                const fighter = ally.fighters[index];
                return (
                    object(member) &&
                    member.line === fighter.line &&
                    member.ordinal === fighter.ordinal &&
                    strings(member.options)
                );
            })
        )
            return {
                choices: draft.choices as Choices,
                members: draft.members,
            };
    } catch {
        // Unsaved input can still be edited in memory when storage is disabled.
    }
    return emptyDraft(ally);
}

export function useDraft(props: AllianceProps, ally: Ally) {
    const key = draftPrefix(props) + ally.key;
    const [drafts, setDrafts] = useState<Record<string, Draft>>({});
    const saved = useMemo(() => restore(props, ally), [props, ally]);
    const draft = drafts[key] ?? saved;
    function update(next: Draft | null) {
        setDrafts((all) => ({ ...all, [key]: next ?? emptyDraft(ally) }));
        try {
            if (next) sessionStorage.setItem(key, JSON.stringify(next));
            else sessionStorage.removeItem(key);
        } catch {
            // The save controller separately requires a durable copy before posting.
        }
    }
    return { draft, update };
}

function isQuestion(item: unknown): item is Question {
    return (
        object(item) &&
        typeof item.key === "string" &&
        typeof item.prompt === "string" &&
        Number.isInteger(item.minimum) &&
        Number.isInteger(item.maximum) &&
        (item.repeats === undefined || typeof item.repeats === "boolean") &&
        typeof item.target_key === "string" &&
        Array.isArray(item.options) &&
        item.options.every(
            (option) =>
                object(option) &&
                typeof option.key === "string" &&
                typeof option.label === "string" &&
                typeof option.summary === "string",
        )
    );
}

function isReview(value: unknown, count: number): value is Review {
    return (
        object(value) &&
        typeof value.complete === "boolean" &&
        typeof value.displayRevision === "string" &&
        typeof value.revision === "string" &&
        typeof value.formationRevision === "string" &&
        Array.isArray(value.questions) &&
        value.questions.every(isQuestion) &&
        Array.isArray(value.profiles) &&
        value.profiles.length === count &&
        value.profiles.every(isModelPreview)
    );
}

type ResponseState = {
    ally: string;
    address: string;
    attempt: number;
    review?: Review;
    equipmentError?: string;
    error?: string;
    signIn?: boolean;
};

export function useReview(
    href: string,
    ally: Ally,
    draft: Draft,
    enabled: boolean,
) {
    const [attempt, setAttempt] = useState(0);
    const [read, setRead] = useState<ResponseState>();
    const url = new URL(href, location.href);
    url.searchParams.set("review", "1");
    url.searchParams.set("ally", ally.key);
    url.searchParams.set("choices", JSON.stringify(draft.choices));
    url.searchParams.set("members", JSON.stringify(draft.members));
    const address = enabled ? url.pathname + url.search : "";
    const count = draft.members.length;

    useEffect(() => {
        if (!address) return;
        const controller = new AbortController();
        const { signal } = controller;
        async function load(
            endpoint = address,
            equipmentError?: string,
        ): Promise<void> {
            try {
                const response = await fetch(endpoint, {
                    method: "GET",
                    signal,
                    credentials: "same-origin",
                    headers: { Accept: "application/json" },
                    cache: "no-store",
                    redirect: "error",
                });
                const result: unknown = await response.json();
                if (signal.aborted) return;
                if (
                    response.ok &&
                    isReview(result, equipmentError ? 0 : count)
                ) {
                    setRead({
                        ally: ally.key,
                        address,
                        attempt,
                        review: result,
                        equipmentError,
                    });
                    return;
                }
                if (!response.ok && object(result)) {
                    const error = fieldErrors(result.errors)
                        ? Object.values(result.errors).flat().join(" ")
                        : result.error;
                    if (typeof error === "string" && error) {
                        if (
                            response.status === 422 &&
                            count &&
                            !equipmentError
                        ) {
                            const terms = new URL(address, location.href);
                            terms.searchParams.set("members", "[]");
                            return load(terms.pathname + terms.search, error);
                        }
                        setRead({
                            ally: ally.key,
                            address,
                            attempt,
                            error,
                            signIn: response.status === 401,
                        });
                        return;
                    }
                }
                throw new Error();
            } catch {
                if (!signal.aborted)
                    setRead({
                        ally: ally.key,
                        address,
                        attempt,
                        error: "The alliance could not be loaded. Check your connection and try again.",
                    });
            }
        }
        void load();
        return () => controller.abort();
    }, [address, ally.key, attempt, count]);
    const current = read?.address === address && read.attempt === attempt;
    return {
        loading: enabled && !current,
        error: current ? read.error : undefined,
        equipmentError: current ? read.equipmentError : undefined,
        signIn: current && read.signIn,
        // Keep the last preview visible. Only a matching revision may be submitted.
        review: read?.ally === ally.key ? read.review : undefined,
        retry: () => setAttempt((value) => value + 1),
    };
}
