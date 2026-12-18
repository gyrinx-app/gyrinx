import type { ComponentProps } from "react";
import {
    Breadcrumbs,
    ButtonLink,
    Card,
    SplitRow,
    Stack,
    Text,
    UserLink,
    WorkflowLayout,
} from "../../ui";

export type ManageTablesProps = {
    breadcrumbs: {
        label: string;
        href?: string;
        person?: ComponentProps<typeof UserLink>;
    }[];
    createHref: string;
    tablesHref: string;
    tables: { name: string; detail: string; href: string }[];
};

export function ManageTables({
    breadcrumbs,
    createHref,
    tablesHref,
    tables,
}: ManageTablesProps) {
    return (
        <WorkflowLayout
            title="Manage tables"
            lead="Edit the tables created for this campaign."
            breadcrumb={
                <Breadcrumbs
                    items={breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : crumb,
                    )}
                />
            }
            actions={
                <ButtonLink href={createHref} size="sm" variant="primary">
                    Create table
                </ButtonLink>
            }
            footer={
                <ButtonLink href={tablesHref} variant="ghost">
                    Back to available tables
                </ButtonLink>
            }
        >
            {tables.length ? (
                <Stack as="ul" spacing="compact">
                    {tables.map((table) => (
                        <li key={table.href}>
                            <Card>
                                <SplitRow>
                                    <div className="min-w-0 wrap-anywhere">
                                        <Text variant="name">{table.name}</Text>
                                        <Text variant="supporting">
                                            {table.detail}
                                        </Text>
                                    </div>
                                    <ButtonLink
                                        href={table.href}
                                        size="sm"
                                        aria-label={`Edit ${table.name}`}
                                    >
                                        Edit
                                    </ButtonLink>
                                </SplitRow>
                            </Card>
                        </li>
                    ))}
                </Stack>
            ) : (
                <Card>
                    <Text variant="name">No campaign tables yet</Text>
                    <Text variant="muted">
                        Create a table to choose which results gangs can roll.
                    </Text>
                </Card>
            )}
        </WorkflowLayout>
    );
}
