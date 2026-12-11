import {
    Field,
    FieldErrors,
    FormSection,
    Link,
    NativeSelect,
    Text,
} from "../../ui";
import { ColourPicker } from "../../ui/ColourPicker";
import { CommandFormPage } from "../../ui/CommandFormPage";

export type CampaignGroupingProps = {
    action: string;
    cancelUrl: string;
    csrfToken: string;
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
    errors,
    grouping,
    groups,
    addLabelHref,
}: CampaignGroupingProps) {
    return (
        <CommandFormPage
            action={action}
            cancelUrl={cancelUrl}
            csrfToken={csrfToken}
            breadcrumb={null}
            title="Gang grouping"
            lead="Choose the default grouping and a colour for each group. Players can change grouping while viewing the table."
            submitLabel="Save"
        >
            {errors.length > 0 && <FieldErrors errors={errors} />}
            <FormSection title="Default grouping" boxed>
                <Field
                    label={grouping.label}
                    htmlFor="campaign-grouping"
                    errors={grouping.errors}
                >
                    <NativeSelect name="grouping" defaultValue={grouping.value}>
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
                        <ColourPicker key={row.name} {...row} />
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
