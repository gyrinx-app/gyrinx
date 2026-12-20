import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { CardChoiceControl } from "../ui";
import { InlineSave, recoverInline, type Inline } from "./InlineSave";

// The roster, Options and Equip share the same interruption rules. Keep
// queued clicks in memory. Only the step already sent may need a replay.
export function useInlineChanges({
    storage,
    csrfToken,
    signInHref,
    refreshSession,
    begin,
    onFrozen,
    saved,
    review,
}: {
    storage: string;
    csrfToken: string;
    signInHref?: string;
    refreshSession?: () => Promise<string>;
    begin: () => boolean;
    onFrozen?: (value: boolean) => void;
    saved: (notice: string) => void;
    review: () => void;
}) {
    const [job, setJob] = useState(() =>
        storage ? recoverInline(storage) : null,
    );
    const queue = useRef<Inline[]>([]);
    const [waiting, setWaiting] = useState(0);
    const active = useRef(job);
    const interrupted = useRef(!!job);
    const previous = useRef(storage);
    useLayoutEffect(() => {
        // Equip switches models without remounting the catalogue.
        if (previous.current !== storage) {
            previous.current = storage;
            const retained = storage ? recoverInline(storage) : null;
            active.current = retained;
            interrupted.current = !!retained;
            setJob(retained);
        }
    }, [storage]);
    useLayoutEffect(() => {
        if (job) onFrozen?.(true);
    }, [job, onFrozen]);

    function start(next: Inline | null) {
        active.current = next;
        onFrozen?.(!!next);
        interrupted.current = false;
        setWaiting(queue.current.length);
        setJob(next);
    }
    const stop = useCallback(() => {
        const count = queue.current.length;
        queue.current = [];
        interrupted.current = true;
        setWaiting(0);
        return count;
    }, []);

    function send(change: Omit<Inline, "key">) {
        if (!storage) return;
        if (active.current) {
            if (
                interrupted.current ||
                !change.counter ||
                !active.current.counter ||
                (change.fields.baseline &&
                    active.current.counter !== change.counter)
            )
                return;
            queue.current.push({ ...change, key: crypto.randomUUID() });
            setWaiting(queue.current.length);
        } else if (begin()) start({ ...change, key: crypto.randomUUID() });
    }
    function dismiss(choice: CardChoiceControl) {
        if (!choice.dismissHref) return;
        send({
            href: choice.dismissHref,
            title: `Dismiss ${choice.label}`,
            fields: { back: choice.back, source: "model", card_key: storage },
        });
    }
    function finish(notice: string, baseline: string) {
        const next = queue.current.shift();
        if (next) {
            // A sheet counter uses the value acknowledged by its predecessor.
            if (baseline) next.fields.baseline = baseline;
            start(next);
        } else {
            start(null);
            saved(notice);
        }
    }
    const dialog = job ? (
        <InlineSave
            key={job.key}
            job={job}
            storage={storage}
            csrfToken={csrfToken}
            signInHref={signInHref}
            refreshSession={refreshSession}
            finish={finish}
            stop={stop}
            cancel={() => {
                start(null);
                review();
            }}
        />
    ) : null;
    return { dialog, send, dismiss, job, waiting };
}
