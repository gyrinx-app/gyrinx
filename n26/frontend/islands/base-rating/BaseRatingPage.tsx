import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
    PageFrame,
    RatingBaseline,
    SaveOnEnter,
    Text,
} from "../../ui";

type Crumb = { label: string; href?: string };

export type BaseRatingPageProps = {
    title: string;
    sectionTitle: string;
    breadcrumbs: Crumb[];
    rating: string;
    errors: string[];
    formErrors: string[];
    description: string;
    cancelUrl: string;
    defaultRating: number;
    hasOverride: boolean;
    csrfToken: string;
};

export function BaseRatingPage(props: BaseRatingPageProps) {
    return (
        <PageFrame
            className="flex flex-col gap-8"
            title={props.title}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) => ({
                        label: crumb.label,
                        href: crumb.href,
                    }))}
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.formErrors.length > 0 && (
                <FieldErrors errors={props.formErrors} />
            )}
            <FormSection boxed title={props.sectionTitle}>
                <RatingBaseline rating={props.defaultRating} />
                <Field
                    label="Base rating *"
                    htmlFor="base-rating"
                    errors={props.errors}
                    description={props.description}
                    descriptionPlacement="before"
                >
                    <Input
                        id="base-rating"
                        name="rating"
                        type="number"
                        required
                        autoFocus
                        min={-2147483647}
                        max={2147483647}
                        step={1}
                        defaultValue={props.rating}
                        rightAddon={
                            <Text as="span" variant="supporting">
                                ¢
                            </Text>
                        }
                    />
                </Field>
            </FormSection>
            <div className="border-t border-box-border pt-6">
                <FormActions>
                    <ButtonLink href={props.cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    <SaveOnEnter />
                    <Button
                        type="submit"
                        name="act"
                        value="remove-override"
                        disabled={!props.hasOverride}
                        formNoValidate
                    >
                        Remove override
                    </Button>
                    <Button type="submit" variant="success">
                        Save
                    </Button>
                </FormActions>
            </div>
        </PageFrame>
    );
}
