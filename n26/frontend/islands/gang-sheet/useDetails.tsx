import { useCallback, useRef, useState, useLayoutEffect } from "react";
import { type CardChoiceControl } from "../../ui";
import type { SaveControls } from "./Decision";
import type { DetailActions } from "./Details";
import { InlineSave, recoverInline, type Inline } from "./InlineSave";
import type { Actions } from "./useSheet";
import type { Sheet } from "./sheet";

export function useDetails(
    sheet: Sheet,
    controls: SaveControls,
    actions: Actions,
) {
    const queue = useRef<Inline[]>([]);
    const storage = controls.recoveryKey + ":details";
    const [job, setJob] = useState<Inline | null>(() =>
        sheet.commands ? recoverInline(storage) : null,
    );
    const active = useRef(job);
    const { onFrozen } = controls;
    useLayoutEffect(() => {
        if (job) onFrozen(true);
    }, [job, onFrozen]);
    const [waiting, setWaiting] = useState(0);
    const interrupted = useRef(false);

    function start(next: Inline | null) {
        active.current = next;
        onFrozen(!!next);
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

    function hide(choice: CardChoiceControl) {
        if (active.current) return;
        const href = choice.restoreHref || choice.dismissHref;
        if (!href || !actions.beginInline()) return;
        start({
            href,
            key: crypto.randomUUID(),
            title: choice.label,
            fields: { back: sheet.href, source: "sheet" },
        });
    }
    const detail: DetailActions = {
        busy: actions.pending,
        onEdit: actions.openDetail,
        saving: job?.counter,
        waiting,
        step(counter, change) {
            if (
                active.current &&
                (interrupted.current ||
                    active.current.counter !== counter.assignment)
            )
                return;
            const next: Inline = {
                key: crypto.randomUUID(),
                href: counter.href,
                counter: counter.assignment,
                title: `${counter.name} ${change > 0 ? "+1" : "−1"}`,
                fields: {
                    back: sheet.href,
                    change: String(change),
                    adjust: "1",
                    baseline: `${counter.value}:${counter.tallied}`,
                },
            };
            if (active.current) {
                queue.current.push(next);
                setWaiting(queue.current.length);
            } else if (actions.beginInline()) start(next);
        },
    };
    function finish(notice: string, baseline: string) {
        // Every click uses the value acknowledged for the previous click.
        const next = queue.current.shift();
        if (next) {
            next.fields.baseline = baseline;
            start(next);
        } else {
            start(null);
            controls.onSaved(notice);
        }
    }
    const dialog = job ? (
        <InlineSave
            key={job.key}
            job={job}
            storage={storage}
            csrfToken={sheet.csrfToken}
            finish={finish}
            stop={stop}
            cancel={() => {
                start(null);
                controls.review();
            }}
        />
    ) : null;
    return { dialog, controls: detail, hide, job };
}
