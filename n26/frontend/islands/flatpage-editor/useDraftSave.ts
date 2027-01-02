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
    type Cover,
    type EditorProps,
    type Proposal,
    type Saved,
} from "./draftClient";
import {
    storedRecovery,
    retain,
    type Interrupted,
    type Recovery,
} from "./draftRecovery";

export type WorkingCopy = {
    title: string;
    value: Block[];
    cover?: Cover | null;
    details?: EditorProps["details"];
};
type SavedCopy = WorkingCopy & Saved & { proposal?: Proposal };

function differs(left: WorkingCopy, right: WorkingCopy) {
    return (
        left.title !== right.title ||
        left.details !== right.details ||
        left.value !== right.value ||
        left.cover?.src !== right.cover?.src ||
        left.cover?.alt !== right.cover?.alt
    );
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
        cover: props.cover,
        details: props.details,
        draftVersion: props.draftVersion,
        savedAt: props.savedAt,
        savedBy: props.savedBy,
        proposal: props.proposal,
    });
    const [recovery, setRecovery] = useState<Recovery | undefined>(() =>
        storedRecovery(props),
    );
    const interrupted = recovery?.work;
    const reopened = recovery?.source === "reload";
    const compareOnly =
        !!interrupted?.compareOnly ||
        recovery?.source === "published" ||
        recovery?.source === "back";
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
            cover: source.cover,
            details: source.details,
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
        setRecovery({ key: recoveryKey, work, source: "current" });
    }

    function keepLaterBlockEdits(value: Block[]) {
        if (recovery?.source !== "current") return;
        const later = documentBody({ ...copy, value });
        keep({ ...recovery.work, later });
    }

    function protectLaterRecovery() {
        const stored = storedRecovery(props);
        if (stored) setRecovery({ ...stored, source: "back" });
    }

    function removeRecovery() {
        if (!recovery) return;
        retain(recovery.key);
        setRecovery(undefined);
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
            if (err instanceof CommandError && err.status === 400) {
                setRefused(copy);
                retain(recoveryKey);
            } else {
                const pending = unfinished();
                const stale =
                    err instanceof CommandError &&
                    (err.status === 409 || err.status === 404);
                if (pending)
                    keep(stale ? { ...pending, compareOnly: true } : pending);
            }
            throw err;
        } finally {
            inFlight.current = null;
            setSaving(false);
        }
    }

    async function retry() {
        if (!interrupted || compareOnly) return;
        let pending = interrupted;
        const { request, later } = interrupted;
        try {
            const receipt = await saveDraft(props, request);
            if (later) {
                pending = {
                    request: {
                        version: request.version,
                        draftVersion: receipt.draftVersion,
                        title: later.title,
                        blocks: later.blocks,
                        cover: later.cover,
                        details: later.details,
                    },
                };
                keep(pending);
                await saveDraft(props, pending.request);
            }
        } catch (err) {
            if (
                err instanceof CommandError &&
                [400, 404, 409].includes(err.status ?? 0)
            )
                keep({ ...pending, compareOnly: true });
            throw err;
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
        keepLaterBlockEdits,
        protectLaterRecovery,
        recoverySource: recovery?.source,
        removeRecovery,
        compareOnly,
        interrupted,
        retry,
        retained,
    };
}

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
    }, [enabled, copy.title, copy.value, copy.cover, copy.details]);
    useEffect(() => {
        if (!enabled) return;
        const timer = window.setTimeout(() => write(), 30_000);
        return () => window.clearTimeout(timer);
    }, [enabled]);
}
