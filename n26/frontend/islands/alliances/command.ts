import { useState } from "react";
import { decisionResult, decisionRequest } from "../../alliances/responses";
import { useWorkflowForm, type WorkflowResult } from "../../ui";
import type { AllianceProps, Ally, Draft, Intent } from "./types";
import { fighterName, money, discardDrafts } from "./workflow";

export type Props = AllianceProps & {
    onNavigate?: (href: string) => void;
    onReload?: () => void;
};

function commandSummary(
    ally: Ally,
    intent: Intent,
    draft: Draft,
    choices: string[],
) {
    const price = money(ally.tithe);
    const title = {
        form: `Form alliance with ${ally.name} for ${price}`,
        form_and_hire: `Form alliance with ${ally.name} for ${price} and add the delegation`,
        hire: `Add the ${ally.name} delegation for free`,
        break: `Break alliance with ${ally.name} for ${price}`,
    }[intent];
    const labels = new URLSearchParams({ title });
    for (const choice of choices) labels.append("detail", choice);
    if (intent === "hire" || intent === "form_and_hire") {
        ally.fighters.forEach((fighter, index) => {
            const names = fighter.groups.flatMap((group) =>
                group.options
                    .filter((option) =>
                        draft.members[index].options.includes(option.key),
                    )
                    .map((option) => option.name),
            );
            labels.append(
                "detail",
                [fighterName(fighter, ally.fighters), ...names].join(" · "),
            );
        });
    }
    return labels;
}

export function useCommand(props: Props) {
    const [summary, setSummary] = useState<URLSearchParams>();
    const navigate =
        props.onNavigate ?? ((href: string) => location.assign(href));
    const form = useWorkflowForm({
        values: {
            request_key: props.requestKey,
            ally: "",
            intent: "",
            choices: "{}",
            members: "[]",
            revision: "",
        },
        errors: {},
        ...decisionRequest(props.commandHref),
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate: navigate,
        onReload: props.onReload,
        interpret(status, data): WorkflowResult | null {
            const result = decisionResult(
                status,
                data,
                form.values.request_key,
                form.uncertain,
            );
            if (result?.kind === "saved") {
                const prior = form.recoveredSubmission;
                const scope =
                    prior?.labels.get("draftScope") ??
                    (prior?.body.get("intent")?.startsWith("form")
                        ? "offer"
                        : undefined);
                discardDrafts(props, scope);
            }
            return result;
        },
    });

    function save(
        ally: Ally,
        intent: Intent,
        revision: string,
        draft: Draft,
        choices: string[],
    ) {
        if (form.frozen || !props.canEdit || !revision) return;
        const labels = commandSummary(ally, intent, draft, choices);
        labels.set("draftScope", props.active?.id ?? "offer");
        const withGroup = intent === "form_and_hire" || intent === "hire";
        setSummary(labels);
        void form.submit(
            new URLSearchParams({
                request_key: form.values.request_key,
                ally: ally.key,
                intent,
                choices: JSON.stringify(props.active ? {} : draft.choices),
                members: JSON.stringify(withGroup ? draft.members : []),
                revision,
            }),
            labels,
        );
    }

    return {
        form,
        summary: summary ?? form.recoveredSubmission?.labels,
        save,
        navigate,
    };
}
