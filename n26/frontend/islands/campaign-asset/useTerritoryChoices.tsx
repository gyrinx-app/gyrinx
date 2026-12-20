import { useEffectEvent, useLayoutEffect, type MouseEvent } from "react";
import { useInlineChanges } from "../../card-actions/useInlineChanges";
import { useChoicePicker } from "../../choices/useChoicePicker";
import type { CardChoiceControl } from "../../ui";
import {
    readTerritory,
    type ChoiceContext,
    type TerritoryRead,
} from "./territoryRead";

export function useTerritoryChoices(
    context: ChoiceContext | null,
    title: string,
    blocked: boolean,
    update: (read: TerritoryRead) => void,
) {
    const choices = useChoicePicker({
        source: context && { ...context, href: context.detailUrl, title },
        blocked: () => blocked || !!inline.job,
        async refresh(signal) {
            if (!context) throw new Error();
            const data = await readTerritory(context, signal);
            if (!signal.aborted) update(data);
        },
    });
    const inline = useInlineChanges({
        storage: context?.key ?? "",
        csrfToken: context?.csrfToken ?? "",
        signInHref: context?.signInHref,
        refreshSession: context
            ? async () => (await readTerritory(context)).choiceContext.csrfToken
            : undefined,
        begin: () => !blocked && !choices.busy && !choices.showing,
        saved: choices.reload,
        review: () => choices.reload(""),
    });
    const busy = !!inline.job || choices.busy;
    const resume = useEffectEvent(() => choices.handleHistory());
    useLayoutEffect(() => {
        if (!context) return;
        window.addEventListener("popstate", resume);
        return () => window.removeEventListener("popstate", resume);
    }, [context]);
    function toggle(choice: CardChoiceControl) {
        const href = choice.restoreHref || choice.dismissHref;
        if (!context || !href || busy || blocked) return;
        choices.remember(choice.key);
        inline.send({
            href,
            title:
                (choice.restoreHref ? "Restore " : "Dismiss ") + choice.label,
            fields: {
                back: choice.back,
                source: "territory",
                card_key: context.key,
                ...(choice.restoreHref
                    ? { dismissal: context.dismissals[choice.key] }
                    : {}),
            },
        });
    }

    return {
        picker: choices.picker,
        choose(
            event: MouseEvent<HTMLAnchorElement>,
            choice: CardChoiceControl,
        ) {
            choices.open(event, choice.key);
        },
        busy,
        feedback: (
            <>
                {inline.dialog}
                {choices.feedback}
            </>
        ),
        controls: context
            ? {
                  csrfToken: context.csrfToken,
                  frozen: busy || blocked,
                  pendingChoice: inline.job?.href,
                  onChoiceVisibility: toggle,
              }
            : null,
    };
}
