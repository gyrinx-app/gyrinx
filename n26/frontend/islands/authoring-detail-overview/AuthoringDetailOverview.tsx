import {
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    InlineGroup,
    Link,
    PageHeader,
    QuickSwitcher,
    Stack,
    Text,
    type QuickSwitcherProps,
} from "../../ui";

type Crumb = {
    label: string;
    href?: string;
};

type Staging = {
    csrfToken: string;
    staged: boolean;
    badge: string;
    badgeColor: "amber" | "green";
    act: string;
    submitLabel: string;
    submitVariant: "success" | "ghost";
};

type GangActionOverview = {
    kind: "gang-action";
    editUrl: string;
    timing: string;
    recipesUrl: string;
    recipesLabel: string;
};

type FighterActionOverview = {
    kind: "action";
    grantUrl: string;
    grantLabel: string;
};

export type AuthoringDetailOverviewProps = {
    title: string;
    breadcrumbs: Crumb[];
    switcher: QuickSwitcherProps;
    staging: Staging | null;
    overview: GangActionOverview | FighterActionOverview | null;
};

function StagingControls({ staging }: { staging: Staging }) {
    return (
        <form method="post">
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={staging.csrfToken}
            />
            <InlineGroup variant="roomy">
                <Badge color={staging.badgeColor}>{staging.badge}</Badge>
                <input type="hidden" name="act" value={staging.act} />
                <Button type="submit" variant={staging.submitVariant} size="sm">
                    {staging.submitLabel}
                </Button>
            </InlineGroup>
        </form>
    );
}

function OverviewStrip({
    overview,
}: {
    overview: GangActionOverview | FighterActionOverview;
}) {
    if (overview.kind === "action") {
        return (
            <ButtonLink href={overview.grantUrl} variant="ghost">
                {overview.grantLabel}
            </ButtonLink>
        );
    }
    return (
        <InlineGroup variant="roomy">
            {overview.editUrl ? (
                <ButtonLink href={overview.editUrl} variant="primary">
                    Edit in builder
                </ButtonLink>
            ) : null}
            <Text as="span" variant="muted">
                {overview.timing}
            </Text>
            <Link href={overview.recipesUrl}>{overview.recipesLabel}</Link>
        </InlineGroup>
    );
}

export function AuthoringDetailOverview(props: AuthoringDetailOverviewProps) {
    return (
        <Stack spacing="roomy">
            <PageHeader
                title={props.title}
                breadcrumb={<Breadcrumbs items={props.breadcrumbs} />}
                trailing={<QuickSwitcher {...props.switcher} />}
                actions={
                    props.staging ? (
                        <StagingControls staging={props.staging} />
                    ) : undefined
                }
            />
            {props.overview ? (
                <OverviewStrip overview={props.overview} />
            ) : null}
        </Stack>
    );
}
