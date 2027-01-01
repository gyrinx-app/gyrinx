import {
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    FormActions,
    FormSection,
    InlineGroup,
    Link,
    PageFrame,
    Stack,
    Table,
    Text,
} from "../../ui";

type ProgressionPlanRow = {
    target: string;
    scope: string;
    setup: string;
};

type StandardEntry = {
    key: string;
    name: string;
    help: string;
    status: string;
    present: number;
    total: number;
};

type ProfileTypeRow = {
    name: string;
    url: string;
    statline: string;
    modifiers: string;
};

type KindRow = {
    name: string;
    url: string;
    summary: string;
    count: number;
};

export type AuthoringFoundationsProps = {
    csrfToken: string;
    action: string;
    indexUrl: string;
    recipesUrl: string;
    subtypeUrl: string;
    progression: {
        attached: number;
        eligible: number;
        excluded: number;
        review: boolean;
        ready: boolean;
        token: string;
        liveUrl: string;
        plan: ProgressionPlanRow[];
    };
    territoryBoons: { income: string; choices: string } | null;
    entries: StandardEntry[];
    profileTypes: ProfileTypeRow[];
    kinds: KindRow[];
};

function csrf(token: string) {
    return <input type="hidden" name="csrfmiddlewaretoken" value={token} />;
}

function statusBadge(status: string) {
    if (status === "complete") return <Badge color="green">complete</Badge>;
    if (status === "incomplete") return <Badge color="amber">incomplete</Badge>;
    return <Badge color="red">missing</Badge>;
}

export function AuthoringFoundations(props: AuthoringFoundationsProps) {
    const { progression } = props;
    return (
        <PageFrame
            title="Foundations"
            lead="The things content is built from. Each has its own page; what the rulebook fixes can be filled in here in one go."
            breadcrumb={
                <Breadcrumbs
                    items={[
                        {
                            label: "Content management",
                            href: props.indexUrl,
                        },
                        { label: "Foundations" },
                    ]}
                />
            }
        >
            <FormSection
                boxed
                title="Fighter progression"
                description="Prepare the shared advancement definitions, test them, then apply the content setup."
            >
                <Stack>
                    <Text variant="body">
                        {progression.attached} of {progression.eligible}{" "}
                        eligible content entries configured.{" "}
                        {progression.excluded} profiles excluded.
                    </Text>
                    {progression.review ? (
                        <>
                            <Alert tone="warning" dismissible={false}>
                                Applying this setup changes action access for
                                existing models and future hires. Starting XP
                                values are preserved. It does not grant past
                                advancements or change player history.
                            </Alert>
                            <Table>
                                <thead>
                                    <tr>
                                        <th scope="col">Content</th>
                                        <th scope="col">Applies to</th>
                                        <th scope="col">Setup</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {progression.plan.map((item) => (
                                        <tr key={item.target}>
                                            <td>{item.target}</td>
                                            <td>{item.scope}</td>
                                            <td>{item.setup}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </Table>
                            <form method="post" action={props.action}>
                                {csrf(props.csrfToken)}
                                <input
                                    type="hidden"
                                    name="progression"
                                    value="live"
                                />
                                <input
                                    type="hidden"
                                    name="plan"
                                    value={progression.token}
                                />
                                <FormActions>
                                    <ButtonLink
                                        href={props.action}
                                        variant="default"
                                    >
                                        Cancel
                                    </ButtonLink>
                                    <Button type="submit" variant="success">
                                        Apply content setup
                                    </Button>
                                </FormActions>
                            </form>
                        </>
                    ) : (
                        <>
                            <Stack>
                                <Text variant="body">
                                    Choose Prepare for testing to create the
                                    advancement definitions. Apply them to
                                    staged content to try advancements and
                                    promotions.
                                </Text>
                                <Text variant="body">
                                    Preparation also restores the shared
                                    standard definitions. Changes to definitions
                                    already in use affect those models.
                                </Text>
                                <Text variant="body">
                                    If the Outcast gang type is staged, this
                                    setup also covers its eligible Leaders. If a
                                    model has no XP counter, open its edit page
                                    and choose Track XP.
                                </Text>
                                <Text variant="body">
                                    Apply to staged content updates staged
                                    profiles and gang types only. When testing
                                    is complete, review the live rollout. Run
                                    this setup again after importing new
                                    profiles.
                                </Text>
                                <Text variant="body">
                                    <Link
                                        href={props.recipesUrl}
                                        underline="always"
                                    >
                                        Read the testing and rollout recipe
                                    </Link>
                                    .
                                </Text>
                            </Stack>
                            <InlineGroup variant="roomy">
                                <form method="post" action={props.action}>
                                    {csrf(props.csrfToken)}
                                    <Button
                                        type="submit"
                                        name="progression"
                                        value="prepare"
                                        variant="success"
                                    >
                                        Prepare for testing
                                    </Button>
                                </form>
                                {progression.ready && (
                                    <>
                                        <form
                                            method="post"
                                            action={props.action}
                                        >
                                            {csrf(props.csrfToken)}
                                            <Button
                                                type="submit"
                                                name="progression"
                                                value="staged"
                                                variant="success"
                                            >
                                                Apply to staged content
                                            </Button>
                                        </form>
                                        <ButtonLink
                                            href={progression.liveUrl}
                                            variant="primary"
                                        >
                                            Review live rollout
                                        </ButtonLink>
                                    </>
                                )}
                            </InlineGroup>
                        </>
                    )}
                </Stack>
            </FormSection>
            <FormSection
                boxed
                title="Territory boons"
                description="Create the standard territory income, standing boons and Income-or-alternative choices from the rulebook."
            >
                <Stack>
                    <Text variant="body">
                        First review income and standing boons, then review boon
                        choices for Settlement and the 11 supported territories.
                        Each preview lists the changes and any authored content
                        it preserves.
                    </Text>
                    <Text variant="body">
                        Current holders start with Income selected. Recruitment
                        discounts and equipment rewards are resolved manually.
                    </Text>
                    {props.territoryBoons ? (
                        <InlineGroup variant="roomy">
                            <ButtonLink
                                href={props.territoryBoons.income}
                                variant="primary"
                                size="sm"
                            >
                                Review income and standing boons
                            </ButtonLink>
                            <ButtonLink
                                href={props.territoryBoons.choices}
                                variant="primary"
                                size="sm"
                            >
                                Review boon choices
                            </ButtonLink>
                        </InlineGroup>
                    ) : (
                        <Text variant="supporting">
                            Ask a site administrator to run Add territory income
                            and standing boons, then Add territory boon choices
                            in Maintenance.
                        </Text>
                    )}
                </Stack>
            </FormSection>
            <FormSection boxed title="Standard content">
                <Table>
                    <tbody>
                        {props.entries.map((entry) => (
                            <tr key={entry.key}>
                                <td>
                                    <InlineGroup>
                                        <Text as="span" variant="body">
                                            {entry.name}
                                        </Text>
                                        {statusBadge(entry.status)}
                                        <Text as="span" variant="muted">
                                            {entry.present} of {entry.total}{" "}
                                            rows
                                        </Text>
                                    </InlineGroup>
                                    <Text variant="supporting">
                                        {entry.help}
                                    </Text>
                                </td>
                                <td>
                                    <form method="post" action={props.action}>
                                        {csrf(props.csrfToken)}
                                        <input
                                            type="hidden"
                                            name="create"
                                            value={entry.key}
                                        />
                                        <Button
                                            type="submit"
                                            size="sm"
                                            variant={
                                                entry.status === "complete"
                                                    ? "default"
                                                    : "success"
                                            }
                                        >
                                            {entry.status === "complete"
                                                ? "Create again"
                                                : "Create the missing rows"}
                                        </Button>
                                    </form>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            </FormSection>
            <FormSection
                boxed
                title="Types"
                description="Select Fighter or Vehicle to manage modifiers for all models of that type."
            >
                <Stack>
                    <Text variant="body">
                        Everything else a model might be called is a{" "}
                        <Link href={props.subtypeUrl} underline="always">
                            subtype
                        </Link>
                        .
                    </Text>
                    {props.profileTypes.length ? (
                        <Table>
                            <tbody>
                                {props.profileTypes.map((profileType) => (
                                    <tr key={profileType.url}>
                                        <td>
                                            <Link href={profileType.url}>
                                                {profileType.name}
                                            </Link>
                                        </td>
                                        <td>
                                            <Text as="span" variant="muted">
                                                {profileType.statline}
                                            </Text>
                                        </td>
                                        <td>{profileType.modifiers}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    ) : (
                        <Text variant="supporting">None yet.</Text>
                    )}
                </Stack>
            </FormSection>
            <FormSection boxed title="Pages">
                <Table>
                    <thead>
                        <tr>
                            <th scope="col">Page</th>
                            <th scope="col">What it is</th>
                            <th scope="col">Rows</th>
                        </tr>
                    </thead>
                    <tbody>
                        {props.kinds.map((kind) => (
                            <tr key={kind.url}>
                                <td>
                                    <Link href={kind.url}>{kind.name}</Link>
                                </td>
                                <td>
                                    <Text as="span" variant="muted">
                                        {kind.summary}
                                    </Text>
                                </td>
                                <td>{kind.count}</td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            </FormSection>
        </PageFrame>
    );
}
