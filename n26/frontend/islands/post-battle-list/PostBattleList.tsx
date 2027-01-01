import {
    useEffect,
    useRef,
    useState,
    type FormEvent,
    type ReactNode,
} from "react";
import { CommandError, fieldErrors, postForm } from "../../http/command";
import {
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
    Link,
    PageFrame,
    Pagination,
    SectionHeading,
    SplitRow,
    Stack,
    Text,
    useWorkflowForm,
} from "../../ui";

type Crumb = { label: string; href?: string };
type Pages = { previous: string; next: string; label: string };

export type CampaignEntry = {
    title: string;
    titleHref: string;
    meta: string;
    saved: string;
    unavailable: string;
    href: string;
    label: string;
    startUrl: string;
    requestKey: string;
    primary: boolean;
};

export type StandaloneReport = {
    title: string;
    meta: string;
    href: string;
    label: string;
    primary: boolean;
};

export type PostBattleListProps = {
    gangName: string;
    csrfToken: string;
    breadcrumbs: Crumb[];
    campaign: {
        id: string;
        title: string;
        empty: string;
        entries: CampaignEntry[];
        pages: Pages | null;
    };
    standalone: {
        id: string;
        title: string;
        intro: string;
        empty: string;
        reports: StandaloneReport[];
        pages: Pages | null;
    };
    start: {
        action: string;
        csrfToken: string;
        recoveryKey: string;
        requestKey: string;
        date: string;
        reference: string;
        errors: string[];
        dateErrors: string[];
        referenceErrors: string[];
    };
    onNavigate?: (url: string) => void;
    onReload?: () => void;
};

export async function startCampaign(
    url: string,
    requestKey: string,
    csrfToken: string,
) {
    const { status, data } = await postForm(
        url,
        new URLSearchParams({
            request_key: requestKey,
            csrfmiddlewaretoken: csrfToken,
        }),
        csrfToken,
    );
    if (
        status === 200 &&
        data.outcome === "saved" &&
        typeof data.nextUrl === "string"
    )
        return data.nextUrl;
    const message =
        fieldErrors(data.errors) && data.errors.__all__
            ? data.errors.__all__[0]
            : "";
    throw new CommandError(
        message ||
            "The save could not be confirmed. Retry this save before making another change.",
        message ? "rejected" : "unknown",
    );
}

function GroupPages({ pages }: { pages: Pages | null }) {
    if (!pages) return null;
    return <Pagination pages={{ ...pages, numbers: [] }} />;
}

function ReportSection({
    id,
    title,
    intro,
    empty,
    children,
    pages,
}: {
    id: string;
    title: string;
    intro?: string;
    empty: string;
    children: ReactNode;
    pages: Pages | null;
}) {
    return (
        <section
            id={id}
            data-busy="off"
            className="border border-box-border bg-surface p-4 sm:p-6"
        >
            <Stack spacing="compact">
                <SectionHeading level={2}>{title}</SectionHeading>
                {intro ? <Text variant="supporting">{intro}</Text> : null}
                {empty ? <Text variant="supporting">{empty}</Text> : children}
                <GroupPages pages={pages} />
            </Stack>
        </section>
    );
}

export function PostBattleList(props: PostBattleListProps) {
    const start = props.start;
    const form = useWorkflowForm({
        values: {
            date: start.date,
            reference: start.reference,
            request_key: start.requestKey,
        },
        errors: {
            ...(start.errors.length ? { __all__: start.errors } : {}),
            ...(start.dateErrors.length ? { date: start.dateErrors } : {}),
            ...(start.referenceErrors.length
                ? { reference: start.referenceErrors }
                : {}),
        },
        commandHref: start.action,
        csrfToken: start.csrfToken,
        recoveryKey: start.recoveryKey,
        onNavigate: props.onNavigate,
        interpret(status, data) {
            if (
                status === 200 &&
                data.outcome === "saved" &&
                typeof data.nextUrl === "string"
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const [starting, setStarting] = useState("");
    const [startUncertain, setStartUncertain] = useState(false);
    const [failedStart, setFailedStart] = useState("");
    const [startError, setStartError] = useState("");
    const started = useRef(false);
    const campaignUnresolved = useRef(false);
    const navigate =
        props.onNavigate ?? ((url: string) => window.location.assign(url));
    const reload = props.onReload;

    useEffect(() => {
        function restore(event: PageTransitionEvent) {
            // Back restores the busy button and the old Record results label.
            if (event.persisted && started.current)
                (reload ?? (() => window.location.reload()))();
        }
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, [reload]);
    useEffect(() => {
        function warn(event: BeforeUnloadEvent) {
            if (!campaignUnresolved.current) return;
            event.preventDefault();
            event.returnValue = true;
        }
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, []);

    async function begin(entry: CampaignEntry) {
        if (form.pending || form.uncertain) return;
        if (
            campaignUnresolved.current &&
            (starting !== entry.startUrl || !startUncertain)
        )
            return;
        campaignUnresolved.current = true;
        setStarting(entry.startUrl);
        setStartUncertain(false);
        setStartError("");
        setFailedStart("");
        try {
            const next = await startCampaign(
                entry.startUrl,
                entry.requestKey,
                props.csrfToken,
            );
            campaignUnresolved.current = false;
            started.current = true;
            navigate(next);
        } catch (error) {
            const unknown =
                !(error instanceof CommandError) || error.outcome === "unknown";
            setFailedStart(entry.startUrl);
            setStartError(
                error instanceof CommandError
                    ? error.message
                    : "The save could not be confirmed. Retry this save before making another change.",
            );
            if (unknown) {
                setStartUncertain(true);
                return;
            }
            campaignUnresolved.current = false;
            setStartUncertain(false);
            setStarting("");
        }
    }

    function onSubmit(event: FormEvent<HTMLFormElement>) {
        if (starting) {
            event.preventDefault();
            return;
        }
        void form.save(event);
    }

    const formErrors = form.errors.__all__ ?? [];

    return (
        <PageFrame
            className="mx-auto flex w-full max-w-4xl flex-col gap-8"
            title="Post-battle"
            lead={props.gangName}
            breadcrumb={<Breadcrumbs items={props.breadcrumbs} />}
        >
            <ReportSection
                id={props.campaign.id}
                title={props.campaign.title}
                empty={props.campaign.empty}
                pages={props.campaign.pages}
            >
                <ul className="divide-y divide-box-border">
                    {props.campaign.entries.map((entry) => (
                        <li
                            key={`${entry.title}-${entry.startUrl || entry.href}`}
                            className="py-3"
                        >
                            <SplitRow>
                                <Stack spacing="tight">
                                    {entry.titleHref ? (
                                        <Link href={entry.titleHref}>
                                            {entry.title}
                                        </Link>
                                    ) : (
                                        <Text variant="emphasis">
                                            {entry.title}
                                        </Text>
                                    )}
                                    <Text variant="supporting">
                                        {entry.meta}
                                    </Text>
                                    {entry.saved ? (
                                        <Text variant="supporting">
                                            {entry.saved}
                                        </Text>
                                    ) : null}
                                    {entry.unavailable ? (
                                        <Text variant="supporting">
                                            {entry.unavailable}
                                        </Text>
                                    ) : null}
                                    {startError &&
                                    failedStart === entry.startUrl ? (
                                        <Alert tone="error" dismissible={false}>
                                            {startError}
                                        </Alert>
                                    ) : null}
                                </Stack>
                                {entry.href ? (
                                    <ButtonLink
                                        href={entry.href}
                                        variant={
                                            entry.primary
                                                ? "primary"
                                                : "default"
                                        }
                                    >
                                        {entry.label}
                                    </ButtonLink>
                                ) : entry.startUrl ? (
                                    <Button
                                        variant="primary"
                                        busy={
                                            starting === entry.startUrl &&
                                            !startUncertain
                                        }
                                        disabled={
                                            form.pending ||
                                            form.uncertain ||
                                            (Boolean(starting) &&
                                                !(
                                                    startUncertain &&
                                                    starting === entry.startUrl
                                                ))
                                        }
                                        onClick={() => void begin(entry)}
                                    >
                                        {entry.label}
                                    </Button>
                                ) : null}
                            </SplitRow>
                        </li>
                    ))}
                </ul>
            </ReportSection>
            <ReportSection
                id={props.standalone.id}
                title={props.standalone.title}
                intro={props.standalone.intro}
                empty={props.standalone.empty}
                pages={props.standalone.pages}
            >
                <ul className="divide-y divide-box-border">
                    {props.standalone.reports.map((report) => (
                        <li key={report.href} className="py-3">
                            <SplitRow>
                                <Stack spacing="tight">
                                    <Text variant="emphasis">
                                        {report.title}
                                    </Text>
                                    <Text variant="supporting">
                                        {report.meta}
                                    </Text>
                                </Stack>
                                <ButtonLink
                                    href={report.href}
                                    variant={
                                        report.primary ? "primary" : "default"
                                    }
                                >
                                    {report.label}
                                </ButtonLink>
                            </SplitRow>
                        </li>
                    ))}
                </ul>
            </ReportSection>
            <Stack
                as="form"
                spacing="page"
                data-busy="off"
                onSubmit={onSubmit}
                aria-busy={form.pending}
            >
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={start.csrfToken}
                />
                <input
                    type="hidden"
                    name="request_key"
                    value={form.values.request_key}
                />
                {form.notice ? (
                    <Alert tone="error" dismissible={false}>
                        {form.notice}
                    </Alert>
                ) : null}
                {formErrors.length > 0 && <FieldErrors errors={formErrors} />}
                <FormSection boxed title="Start a standalone report">
                    <Field
                        label="Date"
                        htmlFor="report-date"
                        errors={form.errors.date ?? []}
                    >
                        <Input
                            id="report-date"
                            name="date"
                            type="date"
                            required
                            value={form.values.date}
                            disabled={form.pending || form.uncertain}
                            onChange={(event) => {
                                form.setValues((current) => ({
                                    ...current,
                                    date: event.target.value,
                                }));
                                form.clearFieldError("date");
                            }}
                        />
                    </Field>
                    <Field
                        label="Reference"
                        htmlFor="report-reference"
                        description="Optional — a scenario or opponent helps you recognise this report."
                        errors={form.errors.reference ?? []}
                    >
                        <Input
                            id="report-reference"
                            name="reference"
                            maxLength={200}
                            value={form.values.reference}
                            disabled={form.pending || form.uncertain}
                            onChange={(event) => {
                                form.setValues((current) => ({
                                    ...current,
                                    reference: event.target.value,
                                }));
                                form.clearFieldError("reference");
                            }}
                        />
                    </Field>
                </FormSection>
                <div className="border-t border-box-border pt-6">
                    <FormActions
                        issueCount={
                            (form.errors.date?.length ?? 0) +
                            (form.errors.reference?.length ?? 0)
                        }
                    >
                        <Button
                            type="submit"
                            variant="success"
                            busy={form.pending}
                            disabled={form.pending || Boolean(starting)}
                        >
                            Start draft
                        </Button>
                    </FormActions>
                </div>
            </Stack>
        </PageFrame>
    );
}
