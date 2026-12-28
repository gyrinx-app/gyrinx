import {
    useEffect,
    useLayoutEffect,
    useEffectEvent,
    useRef,
    useState,
} from "react";
import { CommandError } from "../../http/command";
import { hasPageContent, translateLists, type Block } from "./blocks";
import {
    changePage,
    readPreview,
    saveDraft,
    type EditorProps,
    type Preview,
    type Proposal,
    type Revision,
    type Saved,
} from "./draftClient";

type DialogName =
    "history" | "publish" | "details" | "review" | "discard" | "restore";
type WorkingCopy = { title: string; value: Block[] };
type SavedCopy = WorkingCopy & Saved & { proposal?: Proposal };
export type PageDraft = ReturnType<typeof usePageDraft>;

export function usePageDraft(
    props: EditorProps,
    copy: WorkingCopy,
    baseline: Block[],
) {
    const [saved, setSaved] = useState<SavedCopy>({
        title: props.title,
        value: baseline,
        draftVersion: props.draftVersion,
        savedAt: props.savedAt,
        savedBy: props.savedBy,
        proposal: props.proposal,
    });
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
    const dirty = copy.title !== saved.title || copy.value !== saved.value;
    const active = !!saved.savedAt;
    const locked = conflict || props.needsReview || props.discarded;
    const canPublish =
        (active || dirty) &&
        !locked &&
        !!copy.title.trim() &&
        (!props.creating || copy.value.some(hasPageContent));

    function documentBody() {
        return {
            title: copy.title,
            blocks:
                copy.value === baseline
                    ? props.blocks
                    : translateLists(copy.value, true),
        };
    }
    function version(snapshot: Saved) {
        return { version: props.version, draftVersion: snapshot.draftVersion };
    }

    useEffect(() => {
        if (!dirty && !pending) return;
        function warn(event: BeforeUnloadEvent) {
            if (leaving.current) return;
            event.preventDefault();
            event.returnValue = true;
        }
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [dirty, pending]);

    function open(next?: DialogName) {
        if (busy.current) return;
        if (!conflict) fail("");
        setDialog(next);
    }

    async function run(work: () => Promise<void>, fallback: string) {
        if (busy.current || conflict) return;
        busy.current = true;
        wait(true);
        fail("");
        try {
            await work();
            setDialog(undefined);
        } catch (err) {
            if (err instanceof CommandError && err.status === 409) {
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

    async function saveChanges(proposal?: Proposal) {
        if (!dirty && !proposal) return saved;
        const receipt = await saveDraft(props, {
            ...version(saved),
            ...documentBody(),
            proposal,
        });
        const next = {
            ...copy,
            ...receipt,
            proposal: proposal ?? saved.proposal,
        };
        setSaved(next);
        if (props.creating && !saved.draftVersion) {
            const url = new URL(props.endpoints.edit, location.href);
            const parent = new URLSearchParams(location.search).get("parent");
            if (parent && !proposal?.path)
                url.searchParams.set("parent", parent);
            window.history.replaceState(history.state, "", url);
        }
        return next;
    }

    function save(proposal?: Proposal) {
        if (locked) return;
        return run(async () => {
            await saveChanges(proposal);
        }, "Couldn’t confirm the save. Your edits are still here. Try saving again.");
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
                leaving.current = true;
                window.location.replace(path);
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
