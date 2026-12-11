import {
    Field,
    FieldErrors,
    FormSection,
    Link,
    NativeSelect,
    Text,
    useWorkflowForm,
} from "../../ui";
import { fieldErrors } from "../../http/command";
import { ColourPicker } from "../../ui/ColourPicker";
import { CommandFormPage } from "../../ui/CommandFormPage";

export type CampaignGroupingProps = {
    action: string;
    cancelUrl: string;
    csrfToken: string;
    recoveryKey: string;
    revision: string;
    errors: string[];
    grouping: {
        label: string;
        value: string;
        errors: string[];
        options: { value: string; label: string }[];
    };
    groups: {
        id: string;
        label: string;
        rows: {
            name: string;
            label: string;
            value: string;
            errors: string[];
        }[];
    }[];
    addLabelHref: string;
};

export function CampaignGrouping({
    action,
    cancelUrl,
    csrfToken,
    recoveryKey,
    revision,
    errors,
    grouping,
    groups,
    addLabelHref,
}: CampaignGroupingProps) {
    const workflow = useWorkflowForm({
        values: { revision },
        recoveryKey,
        csrfToken,
        commandHref: action,
        errors: {},
        interpret(status, data) {
            if (
                status === 200 &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            if ((status === 409 || status === 422) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            return null;
        },
    });
    const recovered = workflow.recoveredSubmission?.body;
    return (
        <CommandFormPage
            workflow={workflow}
            onReview={
                workflow.conflicted ? () => workflow.review(action) : undefined
            }
            action={action}
            cancelUrl={cancelUrl}
            csrfToken={csrfToken}
            breadcrumb={null}
            title="Gang grouping"
            lead="Choose the default grouping and a colour for each group. Players can change grouping while viewing the table."
            submitLabel={
                workflow.conflicted
                    ? "Review current grouping"
                    : workflow.uncertain
                      ? "Retry save"
                      : "Save"
            }
        >
            <input
                type="hidden"
                name="revision"
                value={workflow.values.revision}
            />
            {errors.length > 0 && <FieldErrors errors={errors} />}
            <FormSection title="Default grouping" boxed>
                <Field
                    label={grouping.label}
                    htmlFor="campaign-grouping"
                    errors={grouping.errors}
                >
                    <NativeSelect
                        name="grouping"
                        defaultValue={
                            recovered?.get("grouping") ?? grouping.value
                        }
                    >
                        {grouping.options.map(({ value, label }) => (
                            <option key={value} value={value}>
                                {label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            </FormSection>
            {groups.map(({ id, label, rows }) => (
                <FormSection key={id} title={`${label} colours`} boxed>
                    {rows.map((row) => (
                        <ColourPicker
                            key={row.name}
                            {...row}
                            value={recovered?.get(row.name) ?? row.value}
                        />
                    ))}
                </FormSection>
            ))}
            {groups.length === 0 && (
                <>
                    <Text variant="supporting">
                        Add a campaign label to group gangs.
                    </Text>
                    <Link href={addLabelHref}>Add label</Link>
                </>
            )}
        </CommandFormPage>
    );
}
