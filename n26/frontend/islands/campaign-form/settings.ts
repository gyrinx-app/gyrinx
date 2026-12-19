import type { RichTextFieldProps } from "../../ui/RichTextField";

type FieldProps = { label: string; description: string; errors: string[] };
type TextField = FieldProps & { value: string };
type CampaignType = {
    pk: string;
    name: string;
    description: string;
    details: string[];
    checked: boolean;
};

export type CampaignFormProps = {
    action: string;
    requestKey: string;
    viewer: string;
    revision: string;
    cancelHref: string;
    submitLabel: string;
    csrfToken: string;
    errors: string[];
    name: TextField;
    budget: TextField;
    summary: RichTextFieldProps;
    status?: TextField & { options: [string, string][] };
    startingFromPool?: FieldProps & { checked: boolean };
    campaignType?: FieldProps & { options: CampaignType[] };
};

export function isGeneral(
    value: unknown,
    action: string,
    viewer: string,
): value is CampaignFormProps {
    const form = value as CampaignFormProps | undefined;
    return (
        !!form &&
        form.action === action &&
        form.viewer === viewer &&
        !!form.requestKey &&
        typeof form.revision === "string" &&
        !!form.revision &&
        !!form.csrfToken &&
        typeof form.name?.value === "string" &&
        typeof form.budget?.value === "string" &&
        typeof form.status?.value === "string" &&
        Array.isArray(form.status.options) &&
        typeof form.startingFromPool?.checked === "boolean" &&
        typeof form.summary?.initialValue === "string" &&
        !!form.summary.config
    );
}

export function valuesOf(page: CampaignFormProps) {
    return {
        name: page.name.value,
        status: page.status?.value ?? "",
        summary: page.summary.initialValue,
        budget: page.budget.value,
        starting_from_pool: page.startingFromPool?.checked ? "on" : "",
        campaign_type:
            page.campaignType?.options.find((item) => item.checked)?.pk ?? "",
    };
}
export type Draft = ReturnType<typeof valuesOf>;

export function reviewedDraft(
    start: CampaignFormProps,
    typed: Draft,
    current: CampaignFormProps,
    recovered: boolean,
) {
    const before = valuesOf(start);
    const next = valuesOf(current);
    for (const key of Object.keys(next) as (keyof Draft)[]) {
        if (recovered || before[key] !== typed[key]) next[key] = typed[key];
    }
    return next;
}
