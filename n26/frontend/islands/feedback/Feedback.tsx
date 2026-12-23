import { useId, useState } from "react";
import {
    Alert,
    Field,
    FormActions,
    Input,
    NativeSelect,
    Stack,
    Textarea,
} from "../../ui";

export type FeedbackProps = {
    csrfToken: string;
    categories: [string, string][];
    category: string;
    description: string;
    errors: Record<string, string[]>;
    maxImages: number;
    maxMB: number;
};

export function Feedback({
    csrfToken,
    categories,
    category,
    description,
    errors,
    maxImages,
    maxMB,
}: FeedbackProps) {
    const id = useId();
    const [pending, setPending] = useState(false);
    return (
        <Stack
            as="form"
            spacing="generous"
            method="post"
            encType="multipart/form-data"
            onSubmit={() => setPending(true)}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.__all__?.map((error) => (
                <Alert tone="error" dismissible={false} key={error}>
                    {error}
                </Alert>
            ))}
            <Field
                htmlFor={id + "-category"}
                label="Category"
                errors={errors.category}
            >
                <NativeSelect name="category" required defaultValue={category}>
                    <option value="" disabled>
                        Choose a category
                    </option>
                    {categories.map(([value, label]) => (
                        <option value={value} key={value}>
                            {label}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
            <Field
                htmlFor={id + "-description"}
                label="Description"
                errors={errors.description}
                description="For a bug, tell us what you did, what you expected and what happened."
            >
                <Textarea
                    name="description"
                    rows={6}
                    required
                    maxLength={5000}
                    defaultValue={description}
                />
            </Field>
            <Field
                htmlFor={id + "-screenshots"}
                label="Screenshots (optional)"
                errors={errors.screenshots}
                descriptionPlacement="before"
                description={
                    <>
                        Choose up to {maxImages} PNG, JPEG or WebP images, each
                        up to {maxMB} MB. Anyone with the image link can view
                        it.{" "}
                        <strong className="block">
                            Do not upload private information using this form.
                        </strong>
                    </>
                }
            >
                <Input
                    type="file"
                    name="screenshots"
                    accept="image/jpeg,image/png,image/webp"
                    multiple
                    onChange={(event) => {
                        const input = event.currentTarget;
                        const files = Array.from(input.files ?? []);
                        input.setCustomValidity(
                            files.length > maxImages
                                ? "Choose up to " + maxImages + " screenshots."
                                : files.some(
                                        (file) =>
                                            file.size > maxMB * 1024 * 1024,
                                    )
                                  ? "Each screenshot must be " +
                                    maxMB +
                                    " MB or smaller."
                                  : "",
                        );
                        input.reportValidity();
                    }}
                />
            </Field>
            <FormActions submitLabel="Send feedback" pending={pending} />
        </Stack>
    );
}
