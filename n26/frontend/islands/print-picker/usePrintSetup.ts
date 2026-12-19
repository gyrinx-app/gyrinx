import { useEffect, useEffectEvent, useRef, useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    showSuccessToast,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { initialSelection } from "./PrintPicker";
import type { Draft, Editor, PrintSetupProps, SavedSetup } from "./types";

type Intent = "print" | "save";
type Mode = "visit" | "restore" | "review";

function firstDraft(page: PrintSetupProps, retained?: URLSearchParams): Draft {
    if (retained)
        return {
            values: {
                setup_name: retained.get("name") ?? "",
                include_header: retained.has("include_header"),
                include_notes: retained.has("include_notes"),
                include_stash: retained.has("include_stash"),
                orientation:
                    retained.get("orientation") === "landscape"
                        ? "landscape"
                        : "portrait",
            },
            models: page.models,
            picked: {
                fighters: new Set(retained.getAll("fighters")),
                weapons: new Set(retained.getAll("weapons")),
            },
            revision: retained.get("revision") ?? "",
            scratchRevision: retained.get("scratch_revision") ?? "",
        };
    return {
        values: page.values,
        models: page.models,
        picked: initialSelection(page),
        revision: page.revision,
        scratchRevision: page.scratchRevision,
    };
}

function configHref(page: PrintSetupProps) {
    return page.config ? page.here + "?config=" + page.config : page.here;
}

function validSetup(
    value: unknown,
    page: PrintSetupProps,
): value is SavedSetup {
    if (!value || typeof value !== "object") return false;
    const saved = value as SavedSetup;
    return (
        typeof saved.id === "string" &&
        /^[a-z0-9]+$/i.test(saved.id) &&
        typeof saved.name === "string" &&
        typeof saved.revision === "string" &&
        typeof saved.count === "number" &&
        typeof saved.stash === "boolean" &&
        typeof saved.notes === "boolean" &&
        typeof saved.header === "boolean" &&
        ["portrait", "landscape"].includes(saved.orientation) &&
        saved.href ===
            (page.canSave ? page.here + "?config=" + saved.id : "") &&
        saved.printHref === page.printHref + "?config=" + saved.id
    );
}

function validPage(next: PrintSetupProps, page: PrintSetupProps, href: string) {
    return (
        next?.viewerKey === page.viewerKey &&
        next.here === page.here &&
        next.printHref === page.printHref &&
        next.canSave === page.canSave &&
        !!next.csrfToken === page.canSave &&
        next.marker === page.marker &&
        typeof next.gangName === "string" &&
        next.gangHref === page.gangHref &&
        typeof next.revision === "string" &&
        typeof next.scratchRevision === "string" &&
        typeof next.config === "string" &&
        configHref(next) === href &&
        typeof next.values?.setup_name === "string" &&
        ["landscape", "portrait"].includes(next.values.orientation) &&
        typeof next.values.include_stash === "boolean" &&
        typeof next.values.include_header === "boolean" &&
        typeof next.values.include_notes === "boolean" &&
        fieldErrors(next.errors) &&
        Array.isArray(next.models) &&
        next.models.every(
            (m) =>
                typeof m?.id === "string" &&
                typeof m.name === "string" &&
                Array.isArray(m.weapons) &&
                m.weapons.every(
                    (w) =>
                        typeof w?.id === "string" &&
                        typeof w.label === "string",
                ),
        ) &&
        Array.isArray(next.saved) &&
        next.saved.every((s) => validSetup(s, page))
    );
}

function fields(page: PrintSetupProps, draft: Draft, intent: Intent) {
    const { picked, values } = draft;
    const body = new URLSearchParams({
        intent,
        name: values.setup_name,
        config: page.config,
        orientation: values.orientation,
        revision: draft.revision,
        scratch_revision: draft.scratchRevision,
        [page.marker]: "1",
    });
    for (const key of [
        "include_header",
        "include_stash",
        "include_notes",
    ] as const)
        if (values[key]) body.set(key, "on");
    for (const model of draft.models) {
        if (!picked.fighters.has(model.id)) continue;
        body.append("fighters", model.id);
        for (const weapon of model.weapons) {
            if (!picked.weapons.has(weapon.id)) continue;
            body.append("weapons", weapon.id);
            body.set("model-" + weapon.id, model.id);
        }
    }
    return body;
}

export function usePrintSetup({ initial, drafts, open }: Editor) {
    const [page, setPage] = useState(initial);
    const [review, setReview] = useState("");
    const [readError, setReadError] = useState("");
    const [reading, setReading] = useState("");
    const request = useRef<AbortController | null>(null);
    const intent = useRef<Intent>("save");
    const saveButton = useRef<HTMLButtonElement>(null);
    const [submitting, setSubmitting] = useState<Intent>();
    const form = useWorkflowForm({
        values: {
            intent: "",
            name: "",
            config: "",
            revision: "",
            scratch_revision: "",
            orientation: "",
            picker: "",
        },
        errors: initial.errors,
        commandHref: page.here,
        csrfToken: page.csrfToken,
        recoveryKey: page.viewerKey + ":" + page.config,
        interpret(status, data): WorkflowResult | null {
            if (
                status === 422 &&
                data.outcome === "invalid" &&
                fieldErrors(data.errors) &&
                Object.values(data.errors).some((messages) => messages.length)
            )
                return { kind: "invalid", errors: data.errors };
            if (
                status === 409 &&
                data.outcome === "conflict" &&
                fieldErrors(data.errors) &&
                Object.values(data.errors).some(
                    (messages) => messages.length,
                ) &&
                typeof data.reviewHref === "string" &&
                (data.reviewHref === page.here ||
                    data.reviewHref.startsWith(page.here + "?config="))
            ) {
                setReview(data.reviewHref);
                // A different name can create a copy. A newer selection needs explicit review.
                return {
                    kind:
                        data.errors.name && !form.uncertain
                            ? "invalid"
                            : "conflict",
                    errors: data.errors,
                };
            }
            if (
                status !== 200 ||
                data.outcome !== "saved" ||
                typeof data.message !== "string" ||
                !validSetup(data.setup, page) ||
                !data.setup.revision ||
                data.setup.name.toLowerCase() !==
                    draft.values.setup_name.trim().toLowerCase() ||
                data.setup.count !== draft.picked.fighters.size ||
                data.setup.orientation !== draft.values.orientation ||
                data.setup.header !== draft.values.include_header ||
                data.setup.stash !== draft.values.include_stash ||
                data.setup.notes !== draft.values.include_notes
            )
                return null;
            const saved = data.setup;
            drafts.delete(page.config);
            drafts.delete(saved.id);
            const rows = page.saved.filter((row) => row.id !== saved.id);
            if (saved.name) rows.push(saved);
            rows.sort((a, b) => a.name.localeCompare(b.name));
            const values = { ...draft.values, setup_name: saved.name };
            const scratchRevision = saved.name
                ? draft.scratchRevision
                : saved.revision;
            setPage({
                ...page,
                config: saved.id,
                revision: saved.revision,
                scratchRevision,
                saved: rows,
                values,
                focus: null,
            });
            setDraft({
                ...draft,
                revision: saved.revision,
                scratchRevision,
                values,
            });
            history.replaceState(history.state, "", saved.href);
            if (intent.current === "print")
                return { kind: "saved", nextUrl: saved.printHref };
            showSuccessToast(data.message);
            requestAnimationFrame(() =>
                saveButton.current?.focus({ preventScroll: true }),
            );
            return { kind: "updated" };
        },
    });
    const retained = form.recoveredSubmission?.body;
    const [draft, setDraft] = useState(() =>
        retained
            ? firstDraft(initial, retained)
            : (drafts.get(initial.config) ?? firstDraft(initial)),
    );

    function edit(change: Partial<Draft>) {
        const next = { ...draft, ...change };
        // Keep the model-to-weapon mapping the player saw. A refreshed roster
        // cannot silently omit a ticked weapon or move it to a different card.
        drafts.set(page.config, next);
        setDraft(next);
        if (
            change.values &&
            change.values.setup_name !== draft.values.setup_name
        ) {
            form.clearFieldError("name");
            if (form.errors.name) setReview("");
        }
    }

    async function load(href: string, mode: Mode = "visit") {
        if (form.frozen && mode !== "review") {
            history.replaceState(history.state, "", configHref(page));
            return;
        }
        request.current?.abort();
        const controller = new AbortController();
        request.current = controller;
        setReading(href);
        setReadError("");
        try {
            const response = await fetch(href, {
                credentials: "same-origin",
                redirect: "error",
                headers: { Accept: "application/json" },
                signal: controller.signal,
            });
            if (!response.ok) throw new Error();
            const next: PrintSetupProps = await response.json();
            if (controller.signal.aborted) return;
            if (!validPage(next, page, href)) throw new Error();
            function replace() {
                if (mode === "review") drafts.delete(next.config);
                if (
                    mode !== "restore" &&
                    location.pathname + location.search !== href
                )
                    history.pushState(null, "", href);
                open(next, mode !== "restore");
            }
            if (form.conflicted) form.review(replace);
            else replace();
        } catch {
            if (controller.signal.aborted) return;
            if (mode === "restore")
                history.replaceState(history.state, "", configHref(page));
            setReadError(href);
        } finally {
            if (!controller.signal.aborted) {
                request.current = null;
                setReading("");
            }
        }
    }

    const restore = useEffectEvent(() => {
        void load(location.pathname + location.search, "restore");
    });
    useEffect(() => {
        const back = () => restore();
        const show = (event: PageTransitionEvent) => {
            if (event.persisted) restore();
        };
        window.addEventListener("popstate", back);
        window.addEventListener("pageshow", show);
        return () => {
            request.current?.abort();
            window.removeEventListener("popstate", back);
            window.removeEventListener("pageshow", show);
        };
    }, []);

    function save(action: Intent) {
        if (!page.canSave || form.pending || form.conflicted || request.current)
            return;
        const requested = retained?.get("intent");
        if (!form.uncertain || requested)
            intent.current =
                requested === "print"
                    ? "print"
                    : requested === "save"
                      ? "save"
                      : action;
        setSubmitting(intent.current);
        setReadError("");
        setReview("");
        void form.submit(fields(page, draft, intent.current));
    }

    return {
        page,
        draft,
        edit,
        load,
        save,
        form,
        reading,
        submitting,
        saveButton,
        review,
        readError,
    };
}
