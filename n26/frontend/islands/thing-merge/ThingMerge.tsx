import { useEffect, useRef, useState } from "react";
import {
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FormActions,
    FormSection,
    InlineGroup,
    NativeSelect,
    PageFrame,
    Stack,
    Table,
    Text,
} from "../../ui";

export type ThingMergeProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    into: string;
    placeholder: string;
    others: Array<{ pk: string; label: string }>;
    chooseTitle: string;
    chooseDescription: string;
    keepLabel: string;
    readPlanLabel: string;
    plan: boolean;
    refusals: string[];
    refusalTitle: string;
    refusalNote: string;
    previewTitle: string;
    preview: string[];
    gangsTitle: string;
    gangsDescription: string;
    gangs: Array<{
        name: string;
        owner: string;
        assignments: string;
        archived: boolean;
    }>;
    submitLabel: string;
    cancelUrl: string;
    cancelLabel: string;
    breadcrumbs: Array<{ label: string; href?: string }>;
};

export function ThingMerge(props: ThingMergeProps) {
    const [pending, setPending] = useState(false);
    const submitting = useRef(false);

    useEffect(() => {
        function restored(event: PageTransitionEvent) {
            if (!event.persisted) return;
            submitting.current = false;
            setPending(false);
        }
        window.addEventListener("pageshow", restored);
        return () => window.removeEventListener("pageshow", restored);
    }, []);

    return (
        <PageFrame
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) => ({
                        label: crumb.label,
                        href: crumb.href,
                    }))}
                />
            }
        >
            <Stack spacing="page">
                <form method="get" action={props.action}>
                    <FormSection
                        boxed
                        title={props.chooseTitle}
                        description={props.chooseDescription}
                    >
                        <InlineGroup variant="roomy">
                            <Field label={props.keepLabel} htmlFor="into">
                                <NativeSelect
                                    name="into"
                                    id="into"
                                    defaultValue={props.into}
                                >
                                    <option value="">
                                        {props.placeholder}
                                    </option>
                                    {props.others.map((other) => (
                                        <option key={other.pk} value={other.pk}>
                                            {other.label}
                                        </option>
                                    ))}
                                </NativeSelect>
                            </Field>
                            <Button type="submit" variant="primary">
                                {props.readPlanLabel}
                            </Button>
                        </InlineGroup>
                    </FormSection>
                </form>
                {props.plan ? (
                    <form
                        method="post"
                        action={props.action}
                        aria-busy={pending}
                        onSubmit={(event) => {
                            if (!props.submitLabel || submitting.current) {
                                event.preventDefault();
                                return;
                            }
                            submitting.current = true;
                            setPending(true);
                        }}
                    >
                        <input
                            type="hidden"
                            name="csrfmiddlewaretoken"
                            value={props.csrfToken}
                        />
                        <input type="hidden" name="into" value={props.into} />
                        <Stack spacing="page">
                            {props.refusals.length > 0 ? (
                                <Alert
                                    tone="error"
                                    title={props.refusalTitle}
                                    dismissible={false}
                                >
                                    <Text as="ul" variant="body">
                                        {props.refusals.map((words) => (
                                            <li key={words}>{words}</li>
                                        ))}
                                    </Text>
                                    <Text as="p" variant="body">
                                        {props.refusalNote}
                                    </Text>
                                </Alert>
                            ) : (
                                <>
                                    <FormSection
                                        boxed
                                        title={props.previewTitle}
                                    >
                                        <Text as="ul" variant="body">
                                            {props.preview.map((line) => (
                                                <li key={line}>{line}</li>
                                            ))}
                                        </Text>
                                    </FormSection>
                                    {props.gangs.length > 0 ? (
                                        <FormSection
                                            boxed
                                            title={props.gangsTitle}
                                            description={props.gangsDescription}
                                        >
                                            <Table>
                                                <thead>
                                                    <tr>
                                                        <th scope="col">
                                                            Gang
                                                        </th>
                                                        <th scope="col">
                                                            Owner
                                                        </th>
                                                        <th scope="col">
                                                            Assignments
                                                        </th>
                                                    </tr>
                                                </thead>
                                                <tbody>
                                                    {props.gangs.map((gang) => (
                                                        <tr key={gang.name}>
                                                            <td>
                                                                {gang.name}
                                                                {gang.archived ? (
                                                                    <>
                                                                        {" "}
                                                                        <Badge color="ink">
                                                                            Archived
                                                                        </Badge>
                                                                    </>
                                                                ) : null}
                                                            </td>
                                                            <td>
                                                                {gang.owner}
                                                            </td>
                                                            <td>
                                                                {
                                                                    gang.assignments
                                                                }
                                                            </td>
                                                        </tr>
                                                    ))}
                                                </tbody>
                                            </Table>
                                        </FormSection>
                                    ) : null}
                                </>
                            )}
                            <FormActions>
                                <ButtonLink
                                    href={props.cancelUrl}
                                    variant="ghost"
                                >
                                    {props.cancelLabel}
                                </ButtonLink>
                                {props.submitLabel ? (
                                    <Button
                                        type="submit"
                                        variant="danger"
                                        busy={pending}
                                        disabled={pending}
                                    >
                                        {props.submitLabel}
                                    </Button>
                                ) : null}
                            </FormActions>
                        </Stack>
                    </form>
                ) : null}
            </Stack>
        </PageFrame>
    );
}
