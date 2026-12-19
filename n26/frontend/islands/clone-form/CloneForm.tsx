import {
    Breadcrumbs,
    Field,
    FormSection,
    Input,
    Tally,
    UserLink,
    type BadgeMark,
} from "../../ui";
import { CommandFormPage } from "../../ui/CommandFormPage";
import {
    useCreation,
    type CreationProps,
    type Quote,
} from "../../creation/useCreation";

type Person = {
    name: string;
    href?: string;
    badge?: BadgeMark | null;
};

type Crumb = {
    label: string;
    href?: string;
    person?: Person | null;
};

type NameField = {
    label: string;
    value: string;
    errors: string[];
    maxLength: number;
};

export type CloneFormProps = CreationProps & {
    title: string;
    lead: string;
    gangsUrl: string;
    sectionTitle: string;
    fieldId: string;
    name: NameField;
    errors: string[];
    breadcrumbs: Crumb[];
};

function CopyPrice({ quote }: { quote: Quote }) {
    const { available, price, count } = quote;
    const credits = (value: number) => value.toLocaleString("en-GB") + "¢";
    const facts = [
        {
            label: count === 1 ? "Price of copy" : `Price of ${count} models`,
            value: credits(price),
            sub: "",
            strong: false,
            ruled: false,
        },
    ];
    if (available !== null) {
        facts.unshift({
            label: "Available",
            value: credits(available),
            sub: "",
            strong: false,
            ruled: false,
        });
        facts.push({
            label: price > available ? "Short by" : "Remaining",
            value: credits(Math.abs(available - price)),
            sub: "",
            strong: true,
            ruled: true,
        });
    }
    return (
        <FormSection
            boxed
            title="Credits"
            description={
                available === null
                    ? "This gang has no spending limit."
                    : undefined
            }
        >
            <Tally facts={facts} />
        </FormSection>
    );
}

export function CloneForm(props: CloneFormProps) {
    const { title, lead, sectionTitle, fieldId, name, breadcrumbs } = props;
    const {
        workflow: form,
        quote,
        key,
        keyInput,
        bind,
        unavailable,
    } = useCreation(
        props,
        { name: name.value },
        { name: name.errors, __all__: props.errors },
    );
    const original = form.recoveredSubmission?.labels;
    const page = bind(new URLSearchParams({ title }));
    return (
        <CommandFormPage
            {...page}
            cancelUrl={unavailable ? props.gangsUrl : page.cancelUrl}
            title={original?.get("title") ?? title}
            lead={unavailable ? "The original is no longer available." : lead}
            breadcrumb={
                <Breadcrumbs
                    items={breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : {
                                  label: crumb.label,
                                  href: crumb.href || undefined,
                              },
                    )}
                />
            }
        >
            <input
                type="hidden"
                ref={keyInput}
                name="request_key"
                value={key}
            />
            {!unavailable && (
                <>
                    <FormSection boxed title={sectionTitle}>
                        <Field
                            label={`${name.label} *`}
                            htmlFor={fieldId}
                            errors={form.errors.name}
                        >
                            <Input
                                name="name"
                                autoComplete="off"
                                autoFocus={!form.hasErrors}
                                required
                                maxLength={name.maxLength}
                                value={form.values.name}
                                onChange={(event) =>
                                    form.setValues({ name: event.target.value })
                                }
                            />
                        </Field>
                    </FormSection>
                    {quote && <CopyPrice quote={quote} />}
                </>
            )}
        </CommandFormPage>
    );
}
