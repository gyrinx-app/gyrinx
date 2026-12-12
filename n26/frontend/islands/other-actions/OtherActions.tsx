import {
    Breadcrumbs,
    ButtonLink,
    Card,
    PageFrame,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";

export type OtherActionsVisit = {
    title: string;
    body: string;
    href: string;
    label: string;
};

export type OtherActionsProps = {
    gangName: string;
    gangHref: string;
    visit: OtherActionsVisit | null;
    empty: string;
};

export function OtherActions({
    gangName,
    gangHref,
    visit,
    empty,
}: OtherActionsProps) {
    return (
        <PageFrame
            className="max-w-3xl space-y-6"
            title="Other actions"
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: gangName, href: gangHref },
                        { label: "Other actions" },
                    ]}
                />
            }
        >
            {visit ? (
                <Card className="p-6">
                    <Stack>
                        <SectionHeading level={2} variant="card">
                            {visit.title}
                        </SectionHeading>
                        <Text variant="supporting">{visit.body}</Text>
                        <ButtonLink href={visit.href} variant="primary">
                            {visit.label}
                        </ButtonLink>
                    </Stack>
                </Card>
            ) : (
                <Text variant="supporting">{empty}</Text>
            )}
        </PageFrame>
    );
}
