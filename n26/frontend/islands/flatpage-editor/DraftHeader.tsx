import {
    Alert,
    Button,
    ButtonLink,
    Icon,
    MenuAction,
    MenuButton,
    MenuLink,
    MenuSeparator,
    QuickSwitcher,
    StatusText,
} from "../../ui";
import type { PageDraft } from "./usePageDraft";

function SaveStatus({ draft }: { draft: PageDraft }) {
    const { active, dirty, saved, props, save, pending, conflict } = draft;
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
                ? "New page"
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
        pending,
        active,
        dirty,
        view,
        dialog,
        open,
        conflict,
    } = draft;
    const { pages = [], endpoints, creating, canPublish, discarded } = props;
    const access = pages.find((row) => row.href === endpoints.edit)?.access;
    const hasHistory = !creating || draft.saved.draftVersion > 0;
    const canDiscard = !conflict && !discarded && (active || dirty);
    const current = preview?.revision;
    return (
        <div className="fp-row fp-top">
            <QuickSwitcher
                heading="Pages"
                menuLabel="Switch page"
                label="Pages"
                href={endpoints.list}
                placeholder="Search by title or path"
                items={pages.map((row) => ({
                    ...row,
                    label:
                        row.href === endpoints.edit
                            ? draft.title.trim() || "Untitled page"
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
                empty="No matching pages"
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
                    label="Page actions"
                    title="Page actions"
                    size="sm"
                    variant="ghost"
                    trigger={<Icon name="ellipsis" />}
                    disabled={pending || !!dialog}
                >
                    {!creating && (
                        <MenuLink href={props.url} newTab>
                            <span className="inline-flex items-center gap-2">
                                View live page <Icon name="external-link" />
                            </span>
                        </MenuLink>
                    )}
                    {creating && !draft.locked && (
                        <MenuAction onClick={() => open("details")}>
                            Page details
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

export function DraftNotice({ draft }: { draft: PageDraft }) {
    const { props, error, fail, conflict, open, dialog, pending } = draft;
    if (error && !dialog)
        return (
            <Alert tone="error" dismissible={false}>
                {error}{" "}
                {conflict ? (
                    <ButtonLink
                        href={
                            draft.saved.draftVersion || !props.creating
                                ? props.endpoints.edit
                                : props.endpoints.list
                        }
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
            The live page or its audience changed.{" "}
            {props.canPublish
                ? "Review the live page before continuing."
                : "A publisher needs to review it before you can edit this draft."}{" "}
            <ButtonLink
                href={props.url}
                target="_blank"
                rel="noopener"
                size="sm"
            >
                Live page <Icon name="external-link" />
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
