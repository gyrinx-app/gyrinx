import { useEffect, useState } from "react";
import { EntryDialog, EntrySummary } from "./EntryDetails";
import { CoverPreview, SocialCover } from "./SocialCover";
import {
    Alert,
    Button,
    ButtonLink,
    Dialog,
    Field,
    Icon,
    Input,
    NativeSelect,
    SectionHeading,
    StatusText,
    Text,
    TickList,
    TickListGroup,
    TickListOption,
} from "../../ui";
import {
    readHistory,
    type History,
    type PageItem,
    type Revision,
} from "./draftClient";
import type { PageDraft } from "./usePageDraft";

type Props = { draft: PageDraft };
const formatted = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
});

function suggestedPath(title: string, pages: PageItem[]) {
    const parent = new URLSearchParams(location.search).get("parent");
    const prefix =
        parent &&
        pages.some(
            (page) => page.draft !== "new" && page.description === parent,
        )
            ? parent.replace(/\/?$/, "/")
            : "/";
    const slug = title
        .toLowerCase()
        .normalize("NFKD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/['’]/g, "")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");
    return (
        prefix +
        (slug ? slug.slice(0, Math.max(0, 99 - prefix.length)) + "/" : "")
    );
}

function VersionHistory({ draft }: Props) {
    const [history, setHistory] = useState<History>();
    const [failed, setFailed] = useState(false);
    const { props, pending, open, view, error } = draft;
    useEffect(() => {
        let closed = false;
        readHistory(props).then(
            (data) => {
                if (!closed) setHistory(data);
            },
            () => {
                if (!closed) setFailed(true);
            },
        );
        return () => {
            closed = true;
        };
    }, [props]);

    function section(
        kind: Revision["kind"],
        label: string,
        rows: History["published"],
    ) {
        if (!rows.length) return null;
        const name = kind === "revision" ? "version" : "checkpoint";
        return (
            <section>
                <SectionHeading level={3}>{label}</SectionHeading>
                <ul>
                    {rows.map((item) => (
                        <li
                            className="flex items-center justify-between gap-3 py-2"
                            key={item.number}
                        >
                            <div className="min-w-0 wrap-anywhere">
                                <Text variant="strong">
                                    {kind === "revision" && item.number + ". "}
                                    {item.title.trim() ||
                                        (props.changelog
                                            ? "Untitled entry"
                                            : "Untitled page")}
                                </Text>
                                <Text variant="supporting">
                                    {item.author} ·{" "}
                                    {formatted.format(new Date(item.created))}
                                </Text>
                            </div>
                            <Button
                                size="sm"
                                disabled={pending}
                                aria-label={
                                    "Preview " + name + " " + item.number
                                }
                                onClick={() =>
                                    void view("preview", { ...item, kind })
                                }
                            >
                                Preview
                            </Button>
                        </li>
                    ))}
                </ul>
            </section>
        );
    }

    return (
        <Dialog
            title="Version history"
            pending={pending}
            closeLabel="Close"
            onDismiss={() => open()}
            onSubmit={(event) => event.preventDefault()}
            footer={
                <Text variant="supporting">
                    Restoring a version only changes the draft. Checkpoints are
                    kept for 30 days.
                </Text>
            }
        >
            {draft.active && (
                <Text variant="supporting">
                    Current draft saved{" "}
                    {draft.saved.savedBy && "by " + draft.saved.savedBy + " · "}
                    {formatted.format(new Date(draft.saved.savedAt!))}
                </Text>
            )}
            {failed ? (
                <Alert tone="error" dismissible={false}>
                    Could not load version history. Close this window and try
                    again.
                </Alert>
            ) : !history ? (
                <StatusText>Loading versions…</StatusText>
            ) : (
                <>
                    {section(
                        "revision",
                        "Published versions",
                        history.published,
                    )}
                    {section(
                        "snapshot",
                        "Draft checkpoints",
                        history.checkpoints,
                    )}
                    {!history.published.length &&
                        !history.checkpoints.length && (
                            <Text variant="body">
                                No previous versions yet. Your first publication
                                or draft checkpoint will appear here.
                            </Text>
                        )}
                </>
            )}
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
        </Dialog>
    );
}

function PageDetails({ draft }: Props) {
    const { props, saved, pending, dialog, open, finish, error, title } = draft;
    const { groups = [], pages = [] } = props;
    const publishing = dialog === "publish";
    const [path, changePath] = useState(
        () => saved.proposal?.path || suggestedPath(title, pages),
    );
    const [audience, chooseAudience] = useState(saved.proposal?.audience || "");
    const [selected, setSelected] = useState(saved.proposal?.groups || []);
    const restricted = audience === "groups";
    const unavailable =
        restricted &&
        selected.some((id) => !groups.some((group) => group.id === id));
    const validSelection = !restricted || (selected.length > 0 && !unavailable);
    const proposal = { path, audience, groups: restricted ? selected : [] };
    const unchanged =
        saved.proposal?.path === path &&
        saved.proposal.audience === audience &&
        saved.proposal.groups.length === proposal.groups.length &&
        saved.proposal.groups.every(
            (id, index) => id === proposal.groups[index],
        );
    return (
        <Dialog
            title={publishing ? "Publish page" : "Page details"}
            lead={title || "Untitled page"}
            pending={pending}
            closeLabel="Close"
            onDismiss={() => open()}
            onSubmit={(event) => {
                event.preventDefault();
                if (publishing)
                    void finish(
                        { action: "publish" },
                        unchanged ? undefined : proposal,
                    );
                else void draft.save(proposal);
            }}
            footer={
                <div className="flex flex-wrap items-center justify-end gap-2">
                    <Button
                        variant="ghost"
                        disabled={pending}
                        onClick={() => open()}
                    >
                        Cancel
                    </Button>
                    <Button
                        type="submit"
                        variant="success"
                        busy={pending}
                        disabled={
                            pending ||
                            (restricted && !props.groups) ||
                            (publishing &&
                                (!validSelection || !path.trim() || !audience))
                        }
                    >
                        {publishing ? "Publish page" : "Save draft"}
                    </Button>
                </div>
            }
        >
            <Field
                label="Page path"
                htmlFor="new-path"
                description="Use a path like /guides/first-game/."
            >
                <Input
                    id="new-path"
                    disabled={pending}
                    value={path}
                    required={publishing}
                    maxLength={100}
                    onChange={(event) => changePath(event.target.value)}
                />
            </Field>
            <Field label="Who can read this page?" htmlFor="new-audience">
                <NativeSelect
                    id="new-audience"
                    disabled={pending}
                    value={audience}
                    required={publishing}
                    onChange={(event) => chooseAudience(event.target.value)}
                >
                    <option value="">Choose an audience</option>
                    <option value="public">Everyone</option>
                    <option value="signed-in">Signed-in users</option>
                    {(groups.length > 0 || restricted) && (
                        <option value="groups">Selected groups</option>
                    )}
                </NativeSelect>
            </Field>
            {restricted && (
                <>
                    {unavailable && (
                        <Alert tone="warning" dismissible={false}>
                            A selected group is no longer available. Choose
                            groups again before publishing.{" "}
                            <Button
                                size="sm"
                                disabled={pending}
                                onClick={() => setSelected([])}
                            >
                                Clear selection
                            </Button>
                        </Alert>
                    )}
                    {groups.length > 0 && (
                        <TickList>
                            <TickListGroup name="Members of any selected group">
                                {groups.map((group) => (
                                    <TickListOption
                                        key={group.id}
                                        name="groups"
                                        value={String(group.id)}
                                        label={group.name}
                                        checked={selected.includes(group.id)}
                                        disabled={pending}
                                        onChange={(checked) =>
                                            setSelected((ids) =>
                                                checked
                                                    ? [...ids, group.id]
                                                    : ids.filter(
                                                          (id) =>
                                                              id !== group.id,
                                                      ),
                                            )
                                        }
                                    />
                                ))}
                            </TickListGroup>
                        </TickList>
                    )}
                    {!props.groups && (
                        <Alert tone="warning" dismissible={false}>
                            A publisher with group permissions must confirm this
                            audience.
                        </Alert>
                    )}
                    {validSelection &&
                        !groups.some(
                            (group) =>
                                group.member && selected.includes(group.id),
                        ) && (
                            <Alert tone="warning" dismissible={false}>
                                You do not belong to any selected group. You
                                will lose access when you publish.
                            </Alert>
                        )}
                </>
            )}
            {publishing && draft.cover && (
                <CoverPreview cover={draft.cover} title={title} />
            )}
            <Text variant="supporting">
                {publishing
                    ? "Publishing makes this page available to the selected audience immediately."
                    : "The path and audience take effect when you publish."}
            </Text>
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
        </Dialog>
    );
}

function LivePage({ draft }: Props) {
    const { pages = [], url, liveTitle, endpoints } = draft.props;
    const access = pages.find((row) => row.href === endpoints.edit)?.access;
    return (
        <div className="space-y-2 wrap-anywhere">
            <Text variant="strong">
                {draft.dialog === "review" ? liveTitle : draft.title}
            </Text>
            <ButtonLink
                href={url}
                size="sm"
                className="max-w-full whitespace-normal! wrap-anywhere"
                target="_blank"
                rel="noopener"
            >
                {url}
                <Icon name="external-link" />
            </ButtonLink>
            <Text variant="supporting">
                {draft.props.changelog
                    ? "Anyone can read this entry."
                    : access === "Public"
                      ? "Anyone can read this page."
                      : access === "Signed in"
                        ? "Only signed-in users can read this page."
                        : "Only members of the selected groups can read this page."}
            </Text>
        </div>
    );
}

export function DraftDialogs({ draft }: Props) {
    const { dialog, props, pending, open, finish, preview, error } = draft;
    if (!dialog) return null;
    if (dialog === "cover") return <SocialCover draft={draft} />;
    if (dialog === "history") return <VersionHistory draft={draft} />;
    if (dialog === "details" && props.changelog)
        return <EntryDialog draft={draft} />;
    if (
        dialog === "details" ||
        (dialog === "publish" && props.creating && !props.changelog)
    )
        return <PageDetails draft={draft} />;
    const labels = {
        publish:
            props.changelog && props.creating
                ? ["Publish entry?", "Publish entry"]
                : ["Publish changes?", "Publish changes"],
        review: [
            props.changelog
                ? "Review the published entry"
                : "Review the live page",
            "Keep draft",
        ],
        discard: ["Discard draft?", "Discard draft"],
        restore: ["Restore as a draft?", "Restore draft"],
    }[dialog];
    return (
        <Dialog
            title={labels[0]}
            pending={pending}
            closeLabel="Close"
            onDismiss={() => open()}
            onSubmit={(event) => {
                event.preventDefault();
                if (dialog === "restore") {
                    if (preview?.revision)
                        void finish({
                            action: dialog,
                            revision: preview.revision,
                        });
                } else void finish({ action: dialog });
            }}
            footer={
                <div className="flex flex-wrap justify-end gap-2">
                    <Button
                        variant="ghost"
                        disabled={pending}
                        onClick={() => open()}
                    >
                        Cancel
                    </Button>
                    <Button
                        variant={dialog === "discard" ? "danger" : "success"}
                        type="submit"
                        busy={pending}
                        disabled={pending}
                    >
                        {labels[1]}
                    </Button>
                </div>
            }
        >
            {dialog === "publish" && (
                <>
                    {props.changelog ? (
                        <>
                            <Text variant="strong" className="wrap-anywhere">
                                {draft.title}
                            </Text>
                            <EntrySummary draft={draft} publishing />
                        </>
                    ) : (
                        <LivePage draft={draft} />
                    )}
                    {draft.cover && (
                        <CoverPreview cover={draft.cover} title={draft.title} />
                    )}
                    {!props.creating && (
                        <Text variant="body">
                            {props.liveTitle !== draft.title ? (
                                <>
                                    This draft will replace{" "}
                                    <strong className="wrap-anywhere">
                                        {props.liveTitle}
                                    </strong>
                                    .
                                </>
                            ) : (
                                "This draft will replace the live version."
                            )}{" "}
                            {props.changelog
                                ? "The entry keeps its URL."
                                : "The path and audience stay the same."}
                        </Text>
                    )}
                </>
            )}
            {dialog === "review" && (
                <>
                    <LivePage draft={draft} />
                    <Text variant="body">
                        {props.changelog
                            ? "Check the live entry before keeping this draft. Publishing will replace its title, body, date, tags, flairs and cover."
                            : "Check the current page and audience. Keeping your draft lets you continue editing. The live page stays as it is until you publish."}
                    </Text>
                </>
            )}
            {dialog === "discard" && (
                <Text variant="body">
                    {props.creating
                        ? "You can recover this draft from Discarded drafts for 30 days."
                        : `The live ${props.changelog ? "entry" : "page"} stays as it is. You can recover this draft from version history for 30 days.`}
                </Text>
            )}
            {dialog === "restore" && preview?.cover && (
                <CoverPreview
                    cover={preview.cover}
                    title={preview.revision?.title ?? ""}
                />
            )}
            {dialog === "restore" && (
                <Text variant="body">
                    Restore{" "}
                    <strong className="wrap-anywhere">
                        {preview?.revision?.title ||
                            (props.changelog
                                ? "Untitled entry"
                                : "Untitled page")}
                    </strong>{" "}
                    as the working draft?{" "}
                    {draft.active || draft.dirty
                        ? "Your current work will be kept in version history. "
                        : ""}
                    {!props.creating &&
                        (props.changelog
                            ? "The published entry stays the same."
                            : "The live page stays the same.")}
                </Text>
            )}
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
        </Dialog>
    );
}
