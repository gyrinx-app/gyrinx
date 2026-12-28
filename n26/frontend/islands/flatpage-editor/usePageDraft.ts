import {
    useEffect,
    useLayoutEffect,
    useEffectEvent,
    useRef,
    useState,
} from "react";
import { CommandError } from "../../http/command";
import { hasPageContent, type Block } from "./blocks";
import { useAutosave, useDraftSave, type WorkingCopy } from "./useDraftSave";
import { retain } from "./draftRecovery";
import {
    changePage,
    readPreview,
    type EditorProps,
    type Preview,
    type Proposal,
    type Revision,
} from "./draftClient";

type DialogName =
    "history" | "publish" | "details" | "review" | "discard" | "restore";
export type PageDraft = ReturnType<typeof usePageDraft>;

export function usePageDraft(
    props: EditorProps,
    copy: WorkingCopy,
    baseline: Block[],
    configuring: boolean,
) {
    const {
        saved,
        dirty,
        reopened,
        canAutosave,
        saving,
        interrupted,
        retained,
        documentBody,
        version,
        saveChanges,
        retry,
    } = useDraftSave(props, copy, baseline);
    const [dialog, setDialog] = useState<DialogName | undefined>(
        props.discarded ? "history" : undefined,
    );
    const [preview, show] = useState<Preview>();
    const [source, code] = useState(false);
    const [pending, wait] = useState(false);
    const [error, fail] = useState("");
    const [conflict, block] = useState(false);
    const leaving = useRef(false);
    const busy = useRef(false);
    const [needsSession, requireSession] = useState(false);
    const latestUrl =
        props.creating && !saved.draftVersion
            ? props.endpoints.list
            : props.endpoints.edit;
    const active = !!saved.savedAt;
    const locked =
        conflict || !!interrupted || props.needsReview || props.discarded;
    const canPublish =
        (active || dirty) &&
        !locked &&
        !!copy.title.trim() &&
        (!props.creating || copy.value.some(hasPageContent));

    useEffect(() => {
        if (!dirty && !pending && !saving && !interrupted) return;
        function warn(event: BeforeUnloadEvent) {
            if (leaving.current) return;
            event.preventDefault();
            event.returnValue = true;
        }
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [dirty, pending, saving, interrupted]);
    useEffect(() => {
        function refresh(event: PageTransitionEvent) {
            if (
                event.persisted &&
                (leaving.current ||
                    (!dirty && !pending && !saving && !interrupted))
            )
                window.location.reload();
        }
        window.addEventListener("pageshow", refresh);
        return () => window.removeEventListener("pageshow", refresh);
    }, [dirty, pending, saving, interrupted]);

    const showWarning = !!interrupted || (!!error && !dialog);
    useLayoutEffect(() => {
        if (showWarning) window.scrollTo(0, 0);
    }, [showWarning]);

    function open(next?: DialogName) {
        if (busy.current) return;
        if (!conflict) fail("");
        setDialog(next);
    }

    async function run(
        work: () => Promise<void>,
        fallback: string,
        background = false,
    ) {
        if (busy.current || conflict) return;
        busy.current = true;
        if (!background) wait(true);
        fail("");
        try {
            await work();
            setDialog(undefined);
        } catch (err) {
            requireSession(
                err instanceof CommandError &&
                    (err.status === 403 || err.status === 401),
            );
            // A refusal on retry cannot disprove the earlier write. Keep its
            // text for comparison and stop offering the same invalid request.
            if (
                err instanceof CommandError &&
                (err.status === 409 ||
                    (interrupted && (err.status === 400 || err.status === 404)))
            ) {
                block(true);
                setDialog(undefined);
            }
            fail(
                err instanceof CommandError && err.outcome === "rejected"
                    ? err.message
                    : fallback,
            );
        } finally {
            busy.current = false;
            wait(false);
        }
    }

    function save(proposal?: Proposal) {
        if (locked) return;
        return run(
            async () => {
                await saveChanges(proposal);
            },
            "Couldn’t confirm the save. Your edits are still here.",
            !proposal,
        );
    }

    useAutosave(
        copy,
        canAutosave &&
            !locked &&
            !saving &&
            !pending &&
            !dialog &&
            !configuring,
        () => void save(),
    );

    function navigate(path: string) {
        leaving.current = true;
        window.location.replace(path);
    }

    function retrySave() {
        return run(async () => {
            const path = await retry();
            if (path) navigate(path);
        }, "Couldn’t confirm the save. Check your connection and try again.");
    }

    function abandonRetry() {
        retain(props.recoveryKey);
        navigate(latestUrl);
    }

    function finish(
        action: "restore" | "publish" | "discard" | "review",
        proposal?: Proposal,
    ) {
        return run(
            async () => {
                // Preserve unfinished work before a restore or discard. Never send
                // replacement content to the publication endpoint.
                const current = locked ? saved : await saveChanges(proposal);
                const path = await changePage(
                    props,
                    action,
                    version(current),
                    action === "restore" ? preview?.revision : undefined,
                );
                navigate(path);
            },
            action === "publish"
                ? "Couldn’t confirm publication. Check Pages before trying again."
                : "Couldn’t confirm the change. Check Pages before trying again.",
        );
    }

    const writeScroll = useRef<number | null>(null);
    useLayoutEffect(() => {
        if (preview) window.scrollTo(0, 0);
        else if (writeScroll.current !== null) {
            window.scrollTo(0, writeScroll.current);
            writeScroll.current = null;
        }
    }, [preview]);

    function view(mode: "write" | "preview" | "html", revision?: Revision) {
        if (mode === "write") {
            show(undefined);
            code(false);
            return;
        }
        if (preview && !revision) {
            code(mode === "html");
            return;
        }
        return run(async () => {
            const result = await readPreview(
                props,
                version(saved),
                revision ?? documentBody(),
            );
            if (!preview) writeScroll.current = window.scrollY;
            show(result);
            code(mode === "html");
        }, "Preview unavailable. Try again.");
    }

    const shortcut = useEffectEvent((event: KeyboardEvent) => {
        if (
            !(event.metaKey || event.ctrlKey) ||
            event.key.toLowerCase() !== "s" ||
            event.altKey ||
            event.shiftKey
        )
            return;
        event.preventDefault();
        if (
            dirty &&
            !configuring &&
            !document.querySelector("dialog[open]") &&
            !preview?.revision
        )
            void save();
    });
    useEffect(() => {
        const key = (event: KeyboardEvent) => shortcut(event);
        window.addEventListener("keydown", key);
        return () => window.removeEventListener("keydown", key);
    }, []);
    return {
        props,
        saved,
        title: copy.title,
        active,
        pending,
        saving,
        reopened,
        interrupted,
        retained,
        needsSession,
        latestUrl,
        retrySave,
        abandonRetry,
        refreshSession: () => navigate(location.href),
        dirty,
        locked,
        canPublish,
        preview,
        source,
        view,
        error,
        fail,
        conflict,
        dialog,
        open,
        save,
        finish,
    };
}
