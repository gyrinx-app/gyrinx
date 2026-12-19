import { useLayoutEffect, type Ref } from "react";
import { Breadcrumbs, UserLink, type BadgeMark } from "../../ui";
import type { RecordCampaignRollProps } from "./RecordCampaignRoll";
import type { RecordedRollProps } from "./RecordedRoll";

export type DicePage = RecordCampaignRollProps | RecordedRollProps;

export type DiceDetails = {
    title: string;
    lead: string;
    action: string;
    href: string;
    viewer: string;
    recoveryKey: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    cancelLabel: string;
    breadcrumbs: Array<{
        label: string;
        href?: string;
        person?: {
            name: string;
            href?: string;
            badge?: BadgeMark | null;
        } | null;
    }>;
    errors: string[];
};

export type DiceActions = {
    headingRef: Ref<HTMLHeadingElement>;
    onPending: (saving: boolean) => void;
    onRetry: (uncertain: boolean) => void;
    onSaved: (page: RecordedRollProps, notice: string) => void;
};

// The shared form guards page unloads. Back and Forward can also stay inside this page.
export function useRetryGuard(
    uncertain: boolean,
    onRetry: DiceActions["onRetry"],
) {
    useLayoutEffect(() => {
        onRetry(uncertain);
        return () => onRetry(false);
    }, [uncertain, onRetry]);
}

export function trail(page: DiceDetails) {
    return (
        <Breadcrumbs
            items={page.breadcrumbs.map((crumb) =>
                crumb.person
                    ? { label: <UserLink {...crumb.person} /> }
                    : { label: crumb.label, href: crumb.href || undefined },
            )}
        />
    );
}

function sameCampaign(
    value: unknown,
    current: DiceDetails,
): value is DiceDetails {
    if (!value || typeof value !== "object") return false;
    const page = value as Partial<DiceDetails>;
    return (
        page.viewer === current.viewer &&
        page.cancelUrl === current.cancelUrl &&
        typeof page.href === "string" &&
        typeof page.title === "string" &&
        !!page.csrfToken &&
        Array.isArray(page.breadcrumbs) &&
        Array.isArray(page.errors)
    );
}

export function isForm(
    value: unknown,
    current: DiceDetails,
): value is RecordCampaignRollProps {
    if (!sameCampaign(value, current)) return false;
    const page = value as Partial<RecordCampaignRollProps>;
    const action = current.cancelUrl + "rolls/new/";
    return (
        page.kind === "new" &&
        page.action === action &&
        (page.href === action ||
            page.href?.startsWith(action + "?again=") === true) &&
        !!page.recoveryKey &&
        !!page.source?.requestKey &&
        !!page.reason &&
        Array.isArray(page.source.choices) &&
        Array.isArray(page.source.modifierChoices) &&
        Array.isArray(page.dice?.choices) &&
        Array.isArray(page.attribution?.gangs) &&
        Array.isArray(page.attribution?.models) &&
        Array.isArray(page.battle?.options)
    );
}

export function isResult(
    value: unknown,
    current: DiceDetails,
): value is RecordedRollProps {
    if (!sameCampaign(value, current)) return false;
    const page = value as Partial<RecordedRollProps>;
    const prefix = current.cancelUrl + "rolls/";
    if (
        page.kind !== "result" ||
        !page.href?.startsWith(prefix) ||
        page.action !== page.href
    )
        return false;
    const id = page.href.slice(prefix.length, -1);
    return (
        /^[a-z0-9]+$/i.test(id) &&
        id !== "new" &&
        page.href.endsWith("/") &&
        typeof page.mayNote === "boolean" &&
        typeof page.savedOutcome === "string" &&
        typeof page.outcome?.value === "string" &&
        Array.isArray(page.outcome.errors) &&
        Array.isArray(page.groups) &&
        page.groups.every((group) => Array.isArray(group?.faces)) &&
        Array.isArray(page.details) &&
        typeof page.total === "number" &&
        (!page.mayNote ||
            (!!page.recoveryKey &&
                !!page.revision &&
                !!page.requestKey &&
                page.againUrl === prefix + "new/?again=" + id))
    );
}
