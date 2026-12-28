# DF-04: Staff content authoring and ingest

| Metadata | Value |
| --- | --- |
| ID | DF-04 |
| Status | Reviewed against N26 authoring paths |
| Entry point | /n26/authoring/, its ingest and staged-content pages, and the Pages editor at /n26/authoring/pages/ |
| Actors | Staff author or session holder ([ADV-04](../adversaries/adv-04-staff-session.md)) |
| Assets | [A-03 content](../assets/a-03-content.md), [A-05 ingest sheets](../assets/a-05-ingest-sheets.md) |
| Trust boundaries | TB-01, TB-02, TB-03, TB-06 |
| Evidence | [Authoring views](../../../n26/library/views.py), [Authoring verbs](../../../n26/library/authoring.py), [Ingest implementation](../../../n26/library/ingest.py), [Staged-content rules](../../../n26/library/staged.py), [Pages editor](../../../gyrinx/pages/editor.py), [Pages editor routes](../../../gyrinx/pages/editor_urls.py), [Admin MFA gate](../../../gyrinx/admin_site.py) |

## Sequence

~~~mermaid
sequenceDiagram
    actor Author
    participant Browser
    participant App as Staff authoring view
    participant Store as Media storage
    participant DB as PostgreSQL
    Author->>Browser: Edit content or upload CSV
    Browser->>App: Staff request and form, crossing TB-01 and TB-06
    Note over Browser,App: TB-06: staff role grants content-writing authority
    App->>Store: Hold CSV bytes for preview, crossing TB-03
    App->>DB: Read held sheet, plan against library, crossing TB-02
    App-->>Browser: Preview changes, crossing TB-01
    Author->>Browser: Confirm import or put staged row live
    Browser->>App: POST, crossing TB-01 and TB-06
    App->>DB: Atomic import or publication, crossing TB-02
~~~

## Boundaries and controls

| Boundary | From → to | Data and authority crossing | Current control / assumption |
| --- | --- | --- | --- |
| TB-01 | Browser → app | Uploaded files, form fields, row IDs | Django forms and CSRF middleware; ingest validates sheet kind, UTF-8, size and non-empty rows. |
| TB-06 | Staff session → authoring action | Create, change, stage and publish shared content | Authoring views use staff_member_required. The admin-specific current-session MFA gate does not wrap these routes, except the Pages editor. Those routes use admin_gated_patterns, so current-session MFA applies. `python scripts/rule_checks.py pages-admin-gate` requires that wrap. The Pages editor requires FLATPAGE_EDITOR_ENABLED and either page_drafts.change_flatpagedraft or flatpages.change_flatpage. Draft writers can save, preview, restore and upload media. Publication requires flatpages.change_flatpage, plus flatpages.add_flatpage for new pages. The server checks the audience and both versions again at publication. See [Pages permissions](../../explanation/page-drafts.md#who-can-do-what). |
| TB-03 | App → media storage | Held source CSV bytes | UploadedSheet is owner-scoped in DB; storage and URL policy are separate. |
| TB-02 | App → database | Library rows and publication state | Ingest plans current data on each request, performs inside transaction, and records an import event. |

## Failure points

- A staff session without a configured second factor can reach N26 library authoring even while the Django admin gate would require one. The Pages editor uses the admin MFA gate.
- A mistaken or malicious import can change content visible to all players; the preview is a control, but staff authority is broad.
- Held CSVs reside in the default media storage; the repository does not establish whether the deployed bucket/CDN blocks unauthenticated object reads.
- Different staff authors' held rows can share a fixed sheet-type storage key, so one author's upload or cleanup can affect another author's preview and import.
