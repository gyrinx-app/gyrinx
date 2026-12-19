import { useState } from "react";
import { fieldErrors } from "../http/command";
import { Breadcrumbs, Field, FormSection, Input, useWorkflowForm } from ".";
import { CommandFormPage } from "./CommandFormPage";
import type { HoldingResult } from "./AssetGang";

export function dialogHref(href: string) {
    const url = new URL(href, window.location.href);
    url.searchParams.set("dialog", "1");
    return url.pathname + url.search;
}

type Errors = Record<string, string[]>;
type Current = { name: string; income: number | null };
export interface EditHoldingProps {
    heading: string;
    holdingName: string;
    campaignName: string;
    campaignHref: string;
    campaignsHref: string;
    detailHref: string;
    catalogueName: string;
    catalogueIncome: number;
    values: { name: string; income: string; snapshot: string };
    fields: Record<"name" | "income", { label: string; help: string }>;
    errors: Errors;
    conflict: Current | null;
    back: string;
    action: string;
    commandHref: string;
    csrfToken: string;
    recoveryKey: string;
}
function currentValues(value: unknown): value is Current {
    if (!value || typeof value !== "object" || Array.isArray(value))
        return false;
    const data = value as Record<string, unknown>;
    return (
        typeof data.name === "string" &&
        (data.income === null || Number.isInteger(data.income))
    );
}

export function EditHolding(
    props: EditHoldingProps & {
        onNavigate?: (url: string) => void;
        onReload?: () => void;
        onDismiss?: () => void;
        onReview?: () => void;
        onSaved?: (result: HoldingResult) => void;
    },
) {
    const [current, setCurrent] = useState(props.conflict);
    const form = useWorkflowForm({
        ...props,
        commandHref: props.onDismiss
            ? dialogHref(props.commandHref)
            : props.commandHref,
        initialConflict: !!props.conflict,
        interpret(status, data) {
            if (
                status === 200 &&
                props.onSaved &&
                typeof data.message === "string" &&
                (data.detail || data.changes)
            ) {
                props.onSaved({
                    message: data.message,
                    detail: data.detail,
                    changes: data.changes,
                });
                return { kind: "updated" };
            }
            if (
                status === 200 &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            if (
                status === 409 &&
                data.code === "revision_conflict" &&
                currentValues(data.current) &&
                fieldErrors(data.errors)
            ) {
                setCurrent(data.current);
                return { kind: "conflict", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const { values, setValues, errors } = form;
    const conflict = form.conflicted ? current : null;
    return (
        <CommandFormPage
            title={props.heading}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "Campaigns", href: props.campaignsHref },
                        { label: props.campaignName, href: props.campaignHref },
                        { label: props.holdingName, href: props.detailHref },
                        { label: "Edit" },
                    ]}
                />
            }
            workflow={form}
            csrfToken={props.csrfToken}
            action={props.action}
            inlineFields={["name", "income"]}
            cancelUrl={props.back}
            onDismiss={props.onDismiss}
            submitLabel={
                conflict
                    ? "Review current asset"
                    : form.uncertain
                      ? "Retry save"
                      : "Save"
            }
            onReview={
                conflict
                    ? () => form.review(props.onReview ?? props.action)
                    : undefined
            }
            variant={conflict ? "primary" : "success"}
        >
            <input type="hidden" name="snapshot" value={values.snapshot} />
            {conflict && (
                <div
                    role="region"
                    aria-label="Current asset details"
                    className="space-y-1"
                >
                    <p>Current name: {conflict.name || props.catalogueName}.</p>
                    <p>
                        Current income override:{" "}
                        {conflict.income === null
                            ? "None (uses catalogue income)"
                            : `${conflict.income}¢`}
                        .
                    </p>
                </div>
            )}

            <FormSection title="Details" boxed>
                <p className="text-sm text-muted">
                    {props.catalogueName} · {props.catalogueIncome}¢ catalogue
                    income
                </p>
                <Field
                    label={props.fields.name.label}
                    description={props.fields.name.help}
                    descriptionPlacement="before"
                    htmlFor="asset-name"
                    errors={errors.name}
                >
                    <Input
                        name="name"
                        maxLength={200}
                        autoComplete="off"
                        value={values.name}
                        onChange={(e) =>
                            setValues({ ...values, name: e.target.value })
                        }
                    />
                </Field>
                <Field
                    label={props.fields.income.label}
                    description={props.fields.income.help}
                    descriptionPlacement="before"
                    htmlFor="asset-income"
                    errors={errors.income}
                >
                    <Input
                        name="income"
                        type="number"
                        min={0}
                        max={2147483647}
                        inputMode="numeric"
                        rightAddon="¢"
                        value={values.income}
                        onChange={(e) =>
                            setValues({ ...values, income: e.target.value })
                        }
                    />
                </Field>
            </FormSection>
        </CommandFormPage>
    );
}
