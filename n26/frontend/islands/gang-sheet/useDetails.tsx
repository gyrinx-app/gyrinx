import type { CardChoiceControl } from "../../ui";
import { useInlineChanges } from "../../card-actions/useInlineChanges";
import type { SaveControls } from "./Decision";
import type { DetailActions } from "./Details";
import type { Actions } from "./useSheet";
import type { Sheet } from "./sheet";

export function useDetails(
    sheet: Sheet,
    controls: SaveControls,
    actions: Actions,
) {
    const { dialog, job, waiting, send } = useInlineChanges({
        storage: sheet.commands ? controls.recoveryKey + ":details" : "",
        csrfToken: sheet.csrfToken,
        begin: actions.beginInline,
        onFrozen: controls.onFrozen,
        saved: controls.onSaved,
        review: controls.review,
    });
    function hide(choice: CardChoiceControl) {
        const href = choice.restoreHref || choice.dismissHref;
        if (!href) return;
        send({
            href,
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
            send({
                href: counter.href,
                counter: counter.assignment,
                title: `${counter.name} ${change > 0 ? "+1" : "−1"}`,
                fields: {
                    back: sheet.href,
                    change: String(change),
                    adjust: "1",
                    baseline: `${counter.value}:${counter.tallied}`,
                },
            });
        },
    };
    return { dialog, controls: detail, hide, job };
}
