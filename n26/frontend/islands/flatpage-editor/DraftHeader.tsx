import { useState } from "react";
import {
    ActionMenuIcon,
    Alert,
    Button,
    ButtonLink,
    Icon,
    InlineGroup,
    Stack,
    MenuAction,
    MenuButton,
    MenuLink,
    MenuSeparator,
    QuickSwitcher,
    StatusText,
    Textarea,
} from "../../ui";
import { recoveryText } from "./draftRecovery";
import type { PageDraft } from "./usePageDraft";

function SaveStatus({ draft }: { draft: PageDraft }) {
    const { active, dirty, saved, props, save, pending, conflict } = draft;
    if (draft.saving || (draft.interrupted && !conflict))
        return (
            <StatusText as="span">
                {draft.saving ? "Saving…" : "Unsaved"}
            </StatusText>
        );
    if (dirty && !conflict)
        return (
            <Button
                size="sm"
                disabled={pending}
                onClick={() => void save()}
                title="Save draft (Ctrl or ⌘ + S)"
            >
                Save draft
            </Button>
        );
    const stamp =
        saved.savedAt &&
        new Date(saved.savedAt).toLocaleString("en-GB", {
            dateStyle: "medium",
            timeStyle: "short",
        });
    const label = conflict
        ? "Review needed"
        : props.discarded
          ? "Discarded"
          : props.needsReview
            ? "Review needed"
            : active
              ? "Draft saved"
              : props.creating
                ? props.changelog
                    ? "New entry"
                    : "New page"
                : "Published";
    return (
        <span
            className="fp-save-state"
            title={
                stamp
                    ? [saved.savedBy, stamp].filter(Boolean).join(" · ")
                    : label
            }
        >
            <StatusText
                as="span"
                className="inline-flex items-center gap-1 whitespace-nowrap"
            >
                {active && !conflict && !props.needsReview && (
                    <Icon name="check" />
                )}
                {label}
            </StatusText>
        </span>
    );
}

export function DraftHeader({ draft }: { draft: PageDraft }) {
    const {
        props,
        preview,
        source,
        active,
        dirty,
        view,
        dialog,
        open,
        conflict,
    } = draft;
    const pending = draft.pending || draft.saving || !!draft.interrupted;
    const { pages = [], endpoints, creating, canPublish, discarded } = props;
    const section = props.changelog ? "Changelog" : "Pages";
    const actions = props.changelog ? "Entry actions" : "Page actions";
    const access = pages.find((row) => row.href === endpoints.edit)?.access;
    const hasHistory = !creating || draft.saved.draftVersion > 0;
    const canDiscard = !conflict && !discarded && (active || dirty);
    const current = preview?.revision;
    return (
        <div className="fp-row fp-top">
            <QuickSwitcher
                heading={section}
                menuLabel={props.changelog ? "Switch entry" : "Switch page"}
                label={section}
                href={endpoints.list}
                placeholder={
                    props.changelog
                        ? "Search by title"
                        : "Search by title or path"
                }
                items={pages.map((row) => ({
                    ...row,
                    label:
                        row.href === endpoints.edit
                            ? draft.title.trim() ||
                              (props.changelog
                                  ? "Untitled entry"
                                  : "Untitled page")
                            : row.draftTitle?.trim() || row.label,
                    description: [
                        row.description,
                        row.draft === "new"
                            ? "Draft"
                            : row.draft === "changed"
                              ? "Draft changes"
                              : "",
                    ]
                        .filter(Boolean)
                        .join(" · "),
                }))}
                current={endpoints.edit}
                minWidth="21rem"
                hotkey="p"
                disabled={pending}
                empty={
                    props.changelog
                        ? "No matching entries"
                        : "No matching pages"
                }
            />
            {access && (
                <span className="fp-meta fp-access" aria-label="Page audience">
                    {access}
                </span>
            )}
            <span className="fp-meta fp-hint">
                Type <kbd>/</kbd> to insert a block
            </span>
            <div className="fp-grow" />
            {!discarded && (
                <>
                    <Button
                        variant={!preview ? "tint" : "ghost"}
                        size="sm"
                        disabled={pending}
                        aria-pressed={!preview}
                        className={!preview ? "fp-wide" : ""}
                        onClick={() => view("write")}
                    >
                        Write
                    </Button>
                    <Button
                        variant={preview && !source ? "tint" : "ghost"}
                        size="sm"
                        aria-label="Preview"
                        aria-pressed={!!preview && !source}
                        className={preview && !source ? "fp-wide" : ""}
                        disabled={pending || conflict}
                        onClick={() => void view("preview")}
                    >
                        <span className="fp-wide">Preview</span>
                        <Icon className="fp-small size-4" name="eye" />
                    </Button>
                    <Button
                        variant={preview && source ? "tint" : "ghost"}
                        size="sm"
                        aria-pressed={!!preview && source}
                        className="fp-wide"
                        disabled={pending || conflict}
                        onClick={() => void view("html")}
                    >
                        HTML
                    </Button>
                </>
            )}
            {discarded && current && (
                <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => open("history")}
                >
                    History
                </Button>
            )}
            <div className="fp-grow" />
            <div className="fp-status">
                <SaveStatus draft={draft} />
            </div>
            {hasHistory && (
                <Button
                    variant="ghost"
                    size="sm"
                    aria-label="Version history"
                    title="Version history"
                    disabled={pending || conflict}
                    className="fp-wide"
                    onClick={() => open("history")}
                >
                    <Icon name="history" />
                </Button>
            )}
            {!discarded && (
                <MenuButton
                    label={actions}
                    title={actions}
                    size="sm"
                    variant="ghost"
                    trigger={<ActionMenuIcon />}
                    disabled={pending || !!dialog}
                >
                    {!creating && (
                        <MenuLink href={props.url} newTab>
                            <span className="inline-flex items-center gap-2">
                                {props.changelog
                                    ? "View live entry"
                                    : "View live page"}{" "}
                                <Icon name="external-link" />
                            </span>
                        </MenuLink>
                    )}
                    <MenuAction onClick={() => open("cover")}>
                        Social cover
                    </MenuAction>
                    {(creating || props.changelog) &&
                        !draft.locked &&
                        !(props.changelog && preview) && (
                            <MenuAction onClick={() => open("details")}>
                                {props.changelog
                                    ? "Entry details"
                                    : "Page details"}
                            </MenuAction>
                        )}
                    {hasHistory && (
                        <MenuAction
                            disabled={conflict}
                            onClick={() => open("history")}
                        >
                            Version history
                        </MenuAction>
                    )}
                    <MenuAction
                        disabled={conflict}
                        onClick={() => void view("html")}
                    >
                        View HTML
                    </MenuAction>
                    {canDiscard && (
                        <>
                            <MenuSeparator />
                            <MenuAction
                                tone="danger"
                                onClick={() => open("discard")}
                            >
                                Discard draft…
                            </MenuAction>
                        </>
                    )}
                </MenuButton>
            )}
            {current ? (
                <Button
                    variant="primary"
                    size="sm"
                    disabled={pending || conflict || props.needsReview}
                    onClick={() => open("restore")}
                >
                    Restore
                </Button>
            ) : (
                canPublish &&
                !discarded &&
                !props.needsReview && (
                    <Button
                        variant="primary"
                        size="sm"
                        disabled={pending || !draft.canPublish}
                        onClick={() => open("publish")}
                    >
                        Publish…
                    </Button>
                )
            )}
        </div>
    );
}

function InterruptedSave({ draft }: { draft: PageDraft }) {
    const [confirm, ask] = useState(false);
    const [reviewing, review] = useState(draft.reopened);
    const { pending, interrupted, retained, needsSession, error, conflict } =
        draft;
    if (!interrupted) return null;
    const showText = reviewing || conflict;
    const published = draft.recoverySource === "published";
    const earlierTab = draft.recoverySource === "back";
    return (
        <Alert tone="warning" dismissible={false} title="Save interrupted">
            <Stack spacing="compact">
                <p>
                    {error && (conflict || needsSession) && error + " "}
                    {published
                        ? `This ${draft.props.changelog ? "entry" : "page"} was published while you were editing. Copy any changes you need from the earlier draft.`
                        : earlierTab
                          ? "This tab has a later recovery copy. Copy any text you need before returning to your earlier edits."
                          : conflict
                            ? "Copy any edits you want to keep before continuing."
                            : `Keep this tab open. Retry the save to continue editing. This will not publish the ${draft.props.changelog ? "entry" : "page"}.`}
                    {!retained &&
                        " Your browser could not store a recovery copy."}
                </p>
                {draft.reopened && !conflict && (
                    <p>
                        The editor below shows the server copy. Review the text
                        from this tab before retrying.
                    </p>
                )}
                {showText && (
                    <Textarea
                        readOnly
                        rows={6}
                        aria-label="Unsaved text"
                        value={recoveryText(
                            interrupted,
                            draft.props.groups,
                            draft.props.changelog?.tags,
                        )}
                        onFocus={(event) => event.currentTarget.select()}
                    />
                )}
                {confirm ? (
                    <>
                        <p>
                            Remove the recovery copy from this tab? Saved drafts
                            will not change.
                        </p>
                        <Button size="sm" onClick={() => ask(false)}>
                            Cancel
                        </Button>{" "}
                        <Button
                            size="sm"
                            variant="danger"
                            onClick={draft.abandonRetry}
                        >
                            Remove recovery copy
                        </Button>
                    </>
                ) : (
                    <InlineGroup variant="stretch">
                        {!conflict && (
                            <Button
                                size="sm"
                                variant="primary"
                                disabled={pending}
                                busy={pending}
                                onClick={() => void draft.retrySave()}
                            >
                                Retry save
                            </Button>
                        )}
                        {!conflict && (
                            <Button
                                size="sm"
                                onClick={() => review(!reviewing)}
                                aria-expanded={reviewing}
                            >
                                {reviewing ? "Hide text" : "Review text"}
                            </Button>
                        )}
                        {retained &&
                            (needsSession || reviewing) &&
                            !conflict && (
                                <Button
                                    size="sm"
                                    disabled={pending}
                                    onClick={draft.refreshSession}
                                >
                                    {needsSession
                                        ? "Reload to sign in"
                                        : "Reload"}
                                </Button>
                            )}
                        {showText && (
                            <>
                                <ButtonLink
                                    href={draft.latestUrl}
                                    target="_blank"
                                    rel="noopener"
                                    size="sm"
                                >
                                    {draft.latestUrl ===
                                    draft.props.endpoints.list
                                        ? draft.props.changelog
                                            ? "Open Changelog"
                                            : "Open Pages"
                                        : "Open latest copy"}{" "}
                                    <Icon name="external-link" />
                                </ButtonLink>
                                <Button
                                    size="sm"
                                    variant="ghost"
                                    disabled={pending}
                                    onClick={() => ask(true)}
                                >
                                    Remove local copy…
                                </Button>
                            </>
                        )}
                    </InlineGroup>
                )}
            </Stack>
        </Alert>
    );
}

export function DraftNotice({ draft }: { draft: PageDraft }) {
    if (draft.interrupted) return <InterruptedSave draft={draft} />;
    const { props, error, fail, conflict, open, dialog, pending } = draft;
    if (error && !dialog)
        return (
            <Alert tone="error" dismissible={false}>
                {error}{" "}
                {conflict ? (
                    <ButtonLink
                        href={draft.latestUrl}
                        target="_blank"
                        rel="noopener"
                        size="sm"
                    >
                        Open latest copy <Icon name="external-link" />
                    </ButtonLink>
                ) : (
                    <Button size="sm" variant="ghost" onClick={() => fail("")}>
                        Dismiss
                    </Button>
                )}
            </Alert>
        );
    if (!props.needsReview) return null;
    return (
        <Alert tone="warning" dismissible={false}>
            {props.changelog
                ? "The published entry changed."
                : "The live page or its audience changed."}{" "}
            {props.canPublish
                ? props.changelog
                    ? "Review the published entry before continuing."
                    : "Review the live page before continuing."
                : "A publisher needs to review it before you can edit this draft."}{" "}
            <ButtonLink
                href={props.url}
                target="_blank"
                rel="noopener"
                size="sm"
            >
                {props.changelog ? "Live entry" : "Live page"}{" "}
                <Icon name="external-link" />
            </ButtonLink>{" "}
            {props.canPublish && (
                <Button
                    size="sm"
                    onClick={() => open("review")}
                    disabled={pending}
                >
                    Review changes
                </Button>
            )}
        </Alert>
    );
}
