import { Alert, Breadcrumbs, PageFrame, SectionHeading, Text } from "../../ui";

export type AuthoringDeletionProps = {
    title: string;
    lead: string;
    refresh: boolean;
    error: string;
    sectionTitle: string;
    lines: string[];
    asked: string;
    breadcrumbs: Array<{ label: string; href?: string }>;
};

export function AuthoringDeletion(props: AuthoringDeletionProps) {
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
            {props.error ? (
                <Alert tone="error" title="What stopped it" dismissible={false}>
                    <p>{props.error}</p>
                </Alert>
            ) : null}
            <section>
                <SectionHeading level={2}>{props.sectionTitle}</SectionHeading>
                <Text as="ul" variant="body">
                    {props.lines.map((line, index) => (
                        <li key={index}>{line}</li>
                    ))}
                </Text>
            </section>
            <Text as="p" variant="muted">
                {props.asked}
            </Text>
        </PageFrame>
    );
}
