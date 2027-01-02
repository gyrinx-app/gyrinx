import {
    Breadcrumbs,
    DividedList,
    DividedListItem,
    Link,
    PageFrame,
    Stack,
    Text,
} from "../../ui";

type DocsPage = {
    slug: string;
    title: string;
    description: string;
    href: string;
};

export type AuthoringDocsProps = {
    title: string;
    indexHref: string;
    pages: DocsPage[];
};

export function AuthoringDocs(props: AuthoringDocsProps) {
    return (
        <PageFrame
            title={props.title}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        {
                            label: "Content management",
                            href: props.indexHref,
                        },
                        { label: "Documentation" },
                    ]}
                />
            }
        >
            <DividedList>
                {props.pages.map((page) => (
                    <DividedListItem key={page.slug}>
                        <Stack spacing="tight">
                            <Link href={page.href}>{page.title}</Link>
                            <Text variant="muted">{page.description}</Text>
                        </Stack>
                    </DividedListItem>
                ))}
            </DividedList>
        </PageFrame>
    );
}
