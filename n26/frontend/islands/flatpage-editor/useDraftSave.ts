import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import { CommandError } from "../../http/command";
import { translateLists, type Block } from "./blocks";
import {
    saveDraft,
    type EditorProps,
    type Proposal,
    type Saved,
} from "./draftClient";
import { recover, retain, type Interrupted } from "./draftRecovery";

export type WorkingCopy = { title: string; value: Block[] };
type SavedCopy = WorkingCopy & Saved & { proposal?: Proposal };

function differs(left: WorkingCopy, right: WorkingCopy) {
    return left.title !== right.title || left.value !== right.value;
}

function editAddress(path: string, keepParent: boolean) {
    const url = new URL(path, location.href);
    const parent = new URLSearchParams(location.search).get("parent");
    if (parent && keepParent) url.searchParams.set("parent", parent);
    return url.pathname + url.search;
}

function replaceAddress(path: string, keepParent: boolean) {
    window.history.replaceState(
        history.state,
        "",
        editAddress(path, keepParent),
    );
}

export function useDraftSave(
    props: EditorProps,
    copy: WorkingCopy,
    baseline: Block[],
) {
    const { recoveryKey } = props;
    const [saved, setSaved] = useState<SavedCopy>({
        title: props.title,
        value: baseline,
        draftVersion: props.draftVersion,
        savedAt: props.savedAt,
        savedBy: props.savedBy,
        proposal: props.proposal,
    });
    const [interrupted, setInterrupted] = useState(() => recover(recoveryKey));
    const [reopened] = useState(!!interrupted);
    const [refused, setRefused] = useState<WorkingCopy>();
    const [retained, setRetained] = useState(true);
    const [saving, setSaving] = useState(false);
    const inFlight = useRef<{ work: Interrupted; copy: WorkingCopy } | null>(
        null,
    );
    const latest = useRef(copy);
    useLayoutEffect(() => {
        latest.current = copy;
    });
    const dirty = differs(copy, saved);

    function documentBody(source = copy) {
        return {
            title: source.title,
            blocks:
                source.value === baseline
                    ? props.blocks
                    : translateLists(source.value, true),
        };
    }
    function version(snapshot: Saved = saved) {
        return { version: props.version, draftVersion: snapshot.draftVersion };
    }

    function unfinished() {
        const pending = inFlight.current;
        if (!pending) return;
        return {
            ...pending.work,
            later: differs(latest.current, pending.copy)
                ? documentBody(latest.current)
                : undefined,
        };
    }

    const remember = useEffectEvent(() => {
        if (!inFlight.current) return;
        retain(recoveryKey, unfinished());
    });
    useEffect(() => {
        const leave = () => remember();
        window.addEventListener("pagehide", leave);
        return () => window.removeEventListener("pagehide", leave);
    }, []);

    function keep(work: Interrupted) {
        setRetained(retain(recoveryKey, work));
        setInterrupted(work);
    }

    function keepInterruptedEdit(value: Block[]) {
        // A settings form can outlive the request. If the writer applies it
        // afterwards, keep its edits separate from the original retry.
        if (!interrupted || reopened) return;
        keep({
            request: interrupted.request,
            later: documentBody({ title: copy.title, value }),
        });
    }

    async function saveChanges(proposal?: Proposal) {
        if (!dirty && !proposal) return saved;
        const request = { ...version(), ...documentBody(), proposal };
        if (props.resume && !saved.draftVersion)
            replaceAddress(props.resume, true);
        const work = { request };
        inFlight.current = { work, copy };
        retain(recoveryKey, work);
        setSaving(true);
        try {
            const receipt = await saveDraft(props, request);
            const next = {
                ...copy,
                ...receipt,
                proposal: proposal ?? saved.proposal,
            };
            setSaved(next);
            setRefused(undefined);
            retain(recoveryKey);
            if (props.creating && !saved.draftVersion)
                replaceAddress(props.endpoints.edit, !proposal?.path);
            return next;
        } catch (err) {
            if (
                err instanceof CommandError &&
                err.outcome === "rejected" &&
                err.status !== 403 &&
                err.status !== 401
            ) {
                // Retry a validation refusal only after a change or a manual save.
                setRefused(copy);
                retain(recoveryKey);
            } else {
                const pending = unfinished();
                if (pending) keep(pending);
            }
            throw err;
        } finally {
            inFlight.current = null;
            setSaving(false);
        }
    }

    async function retry() {
        if (!interrupted) return;
        const { request, later } = interrupted;
        const receipt = await saveDraft(props, request);
        if (later) {
            const next = {
                version: request.version,
                draftVersion: receipt.draftVersion,
                title: later.title,
                blocks: later.blocks,
            };
            keep({ request: next });
            await saveDraft(props, next);
        }
        retain(recoveryKey);
        return editAddress(
            props.endpoints.edit,
            props.creating && !request.proposal?.path && !saved.proposal?.path,
        );
    }

    return {
        saved,
        saving,
        dirty,
        reopened,
        canAutosave: dirty && (!refused || differs(copy, refused)),
        version,
        documentBody,
        saveChanges,
        keepInterruptedEdit,
        interrupted,
        retry,
        retained,
    };
}

/** The quiet timer follows edits. The second timer bounds the wait during
 * continuous writing and starts afresh after each acknowledged save. */
export function useAutosave(
    copy: WorkingCopy,
    enabled: boolean,
    save: () => void,
) {
    const write = useEffectEvent(save);
    useEffect(() => {
        if (!enabled) return;
        const timer = window.setTimeout(() => write(), 2000);
        return () => window.clearTimeout(timer);
    }, [enabled, copy.title, copy.value]);
    useEffect(() => {
        if (!enabled) return;
        const timer = window.setTimeout(() => write(), 30_000);
        return () => window.clearTimeout(timer);
    }, [enabled]);
}
