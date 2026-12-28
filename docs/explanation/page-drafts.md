# Page drafts and publication

The public reader, navigation, search and discovery feeds read Django's
`FlatPage`. An editor can leave a draft unfinished without changing anything
in that table. In particular, an unpublished page has no public URL and
cannot reserve a path.

## Where the content lives

| Record | Purpose | Lifetime |
| --- | --- | --- |
| `FlatPageDraft` | One working copy with validated blocks, protected source, rendered HTML, title and proposed settings | Active until published or discarded |
| `FlatPageDraftSnapshot` | Previous working copy, including proposed settings and the author and time of that save | Recoverable for 30 days after the checkpoint |
| `FlatPageDocument` and `FlatPageRevision` | Numbered, published versions of a page | Kept for the life of the page |
| `FlatPage` | Live title, HTML, URL, sign-in setting and site membership | Changed only on publication or through existing admin tools |

The separate `page_drafts` Django app keeps unfinished copies out of the
[content export](../operations/content-data-management.md). A database
backup still needs to include them. Uploads use the existing media store.
A file may be accessible to anyone with its URL even while its page is a draft.

An existing page has one shared working copy. The unique relation to
`FlatPage` prevents a second one. For a new page, the draft UUID identifies
the work before it has a public path. Opening an editor does not create a row.
A new draft can lack a title, body text, path or audience. The server still
validates the block structure and only accepts protected HTML from stored
source.

## Who can do what

Every editor must be active staff with access to the staff area. Existing
pages also require the current site and the page's group access, even for
superusers. Custom templates stay in their original editor.

| Action | Django permissions |
| --- | --- |
| Work on drafts of accessible pages | `page_drafts.change_flatpagedraft` or `flatpages.change_flatpage` |
| Start a new draft | Draft editing plus `page_drafts.add_flatpagedraft`, or permission to publish new pages |
| Publish changes to an existing page | `flatpages.change_flatpage` |
| Publish a new page | Both `flatpages.change_flatpage` and `flatpages.add_flatpage` |
| Select groups for a new page | Also requires `pages.add_flatpagevisibility` |

Only the creator and staff who can publish new pages can open an unpublished
page. After publication the page's access rules apply. For draft-only staff,
grant the two draft permissions and leave the flat page admin permissions
unassigned. Existing publishers need no new grants.

## Saving and resolving conflicts

Each write includes the live version the editor saw and an integer draft
version. The live version covers the page ID, path, title, body, template,
revision number, sites, sign-in setting and group rules. The draft version
increases on every change, including closing a draft.

The service locks an existing page before checking access and locking its
draft. This also serialises the first edit when the draft row is absent.
For a new page, the first save locks the site before checking the draft
UUID. Two concurrent copies of that request receive the same saved version.
Later saves lock just the draft.

After a lost response, a retry can acknowledge only the previous save by
that editor from that exact version. The server compares a digest of the
submitted title, blocks and page settings before filling in omitted fields.
This keeps a tab with an old audience from accepting a change made in another
tab. Restoring, discarding, reviewing or publishing clears the receipt.

If the live page changes under a draft, a publisher must review it before
keeping the draft against the new live version. A second change invalidates
that review. Discarding a draft leaves the live page alone.

## History and recovery

Saves update the working copy in place. On the next changed save at least
15 minutes after the last checkpoint, the service keeps the preceding
copy. It also keeps the preceding copy when a different writer takes over,
before replacing a draft from history and before discarding it. Restoring
either a published revision or a checkpoint only creates a working copy.
Restoring content to an existing page keeps its current URL and access rules.

The daily `prune_page_drafts` task removes expired snapshots and discarded
new drafts after 30 days. Recovery checks the cutoff even if the task runs
late. Active drafts do not expire. Closed drafts attached to live pages
keep a counter and no working content so old tabs stay invalid. Deleting
a page deletes its drafts and history. Removing a staff account clears
its author references.

## Publication and rollout

Publication takes the exact saved version that was reviewed. The server
checks permissions, access and both versions again inside a transaction.
A new page also needs a valid, available path, a title, content and an
audience compatible with its parent pages. Group membership rules and
the page are written together. Existing pages retain their live settings.

The first changed publication of a legacy page preserves its original HTML
as revision 1. Editing a title alone preserves the body byte for byte.
A new page starts at revision 1. Publication updates the reader's HTML,
records the revision and closes the draft together. Image preparation
starts after commit. A failed transaction leaves the draft available.
A retry of the same publication cannot allocate a second page or revision.

Apply the additive migrations before serving draft requests. No page needs
conversion or backfill. Use separate URLs for draft commands so older
servers cannot treat a save as publication. On rollback, disable the editor
with `FLATPAGE_EDITOR_ENABLED` and retain the tables. Existing published
pages continue to work. Restore a draft-aware editor before resuming work
on unpublished changes.

## Staff command contract

The staff editor uses `/n26/authoring/pages/<page_id>/draft/` for a live page
and `/n26/authoring/pages/drafts/<draft_id>/` for a new one. Use Django's
`flatpage-draft-<action>` URL names with the matching keyword argument.
The staff and second-factor gate applies to both. Responses are uncached.

JSON commands use POST with a CSRF token, `Accept: application/json`, the
live `version` string and the numeric `draftVersion`. The initial counter is
zero. Use the acknowledged counter from the last successful save. Never
automatically retry a conflict with a newer counter.

| Action | Additional input | Result |
| --- | --- | --- |
| `save` | Title, blocks and optionally a new page's proposed path, audience and group IDs in `proposal` | Acknowledged counter, author and time. Omitting the proposal preserves it. |
| `preview` | Title and blocks, or a `revision` or `snapshot` number. Optional `dark` flag | Sanitised preview and body HTML without saving |
| `restore` | One `revision` or `snapshot` number | Acknowledged working copy |
| `review` | None | Keeps the draft against the live version reviewed by a publisher |
| `discard` | None | Recovery checkpoint and return URL |
| `publish` | None | URL of the live page's editor, or the directory if the publisher has no access |

`history` uses GET and returns only version metadata. `upload` takes a multipart
POST with the same CSRF and staff checks as other writes. It stores a media
file independently of a save.

A validation error (400) leaves the draft untouched. A conflict (409) means
another change invalidated the editor's copy. Keep the local text available
while the writer checks the latest version. A missing or inaccessible target
or an expired session requires a fresh permission check before continuing.
