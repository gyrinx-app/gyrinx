import { useId } from "react";
import { Field, NativeSelect, Stack } from "../../ui";

export type CampaignRollAttributionProps = {
    gang: string;
    miniature: string;
    gangErrors: string[];
    miniatureErrors: string[];
    gangs: { value: string; label: string }[];
    models: { value: string; label: string; gang: string }[];
};

export function CampaignRollAttribution(
    props: CampaignRollAttributionProps & {
        frozen: boolean;
        onChange: (
            changes: Partial<
                Pick<CampaignRollAttributionProps, "gang" | "miniature">
            >,
        ) => void;
    },
) {
    const id = useId();
    const { gang, miniature } = props;
    const models = props.models.filter((model) => model.gang === gang);
    return (
        <Stack spacing="generous">
            <Field
                label="Gang"
                htmlFor={`${id}-gang`}
                errors={props.gangErrors}
            >
                <NativeSelect
                    disabled={props.frozen}
                    id={`${id}-gang`}
                    name="gang"
                    value={gang}
                    onChange={(event) => {
                        props.onChange({
                            gang: event.target.value,
                            miniature: "",
                        });
                    }}
                >
                    <option value="">No related gang</option>
                    {props.gangs.map((option) => (
                        <option key={option.value} value={option.value}>
                            {option.label}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
            <Field
                label="Model"
                htmlFor={`${id}-model`}
                errors={props.miniatureErrors}
                description={
                    !gang
                        ? "Select a gang to link this roll to a model."
                        : models.length === 0
                          ? "No models in this gang."
                          : "Optional. Select a model from this gang."
                }
            >
                <NativeSelect
                    id={`${id}-model`}
                    name="miniature"
                    value={miniature}
                    disabled={props.frozen || !gang}
                    onChange={(event) =>
                        props.onChange({ miniature: event.target.value })
                    }
                >
                    <option value="">No related model</option>
                    {models.map((option) => (
                        <option key={option.value} value={option.value}>
                            {option.label}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
        </Stack>
    );
}
