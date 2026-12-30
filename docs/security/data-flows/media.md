# DF-05: Uploads and media delivery

| Metadata | Value |
| --- | --- |
| ID | DF-05 |
| Status | Reviewed against upload code; deployed bucket policy unverified |
| Entry point | /tinymce/upload/, N26 picture/artwork forms, N26 authoring ingest, Pages editor uploads (`/n26/authoring/pages/<pk>/upload/` and `/n26/authoring/pages/new/upload/`), signed-in profile pictures (`/user/@<username>/settings/`), /feedback/ |
| Actors | Player ([ADV-02](../adversaries/adv-02-player.md)), staff author ([ADV-04](../adversaries/adv-04-staff-session.md)), public reader ([ADV-01](../adversaries/adv-01-anonymous.md)) |
| Assets | [A-04 media](../assets/a-04-media.md), [A-05 ingest sheets](../assets/a-05-ingest-sheets.md) |
| Trust boundaries | TB-01, TB-02, TB-03 |
| Evidence | [TinyMCE upload view](../../../n23/core/views/upload.py), [UploadedFile validation](../../../n23/core/models/upload.py), [shared picture conversion](../../../gyrinx/images.py), [N26 picture conversion](../../../n26/core/images.py), [profile pictures](../../../gyrinx/accounts/profile_settings.py), [feedback screenshots](../../../gyrinx/site/feedback.py), [Pages editor uploads](../../../gyrinx/pages/editor.py), [Pages draft uploads](../../../gyrinx/pages/drafts/api.py), [flatpage renditions](../../../gyrinx/pages/images.py), [flatpage image task](../../../gyrinx/pages/tasks.py), [Artwork storage/lookup](../../../gyrinx/artwork.py), [Held sheets](../../../n26/library/models/staging.py), [sheet storage](../../../n26/library/ingest.py), [Production storage settings](../../../gyrinx/storage_settings.py) |

## Sequence

~~~mermaid
sequenceDiagram
    actor Uploader
    actor Reader
    participant Browser
    participant App as Django upload view
    participant Task as prepare_flatpage_images
    participant DB as PostgreSQL
    participant Media as GCS or CDN
    Uploader->>Browser: Choose raster image, profile picture, feedback screenshot, artwork SVG, or authoring CSV
    Browser->>App: Multipart POST, crossing TB-01
    Note over Browser,App: TB-01: filename, MIME claim and bytes are client-controlled
    App->>App: Validate quota/type/size or decode and re-encode picture
    App->>Media: Save object, crossing TB-03
    App->>DB: Store owner and object name, crossing TB-02
    App-->>Browser: Object address, crossing TB-01
    App->>Task: Enqueue after flatpage publication
    Task->>Media: Read upload and save renditions, crossing TB-03
    Task->>DB: Store FlatPageImage sizes, crossing TB-02
    Reader->>Media: GET object or rendition address, crossing TB-03
    Note over Reader,Media: TB-03: media serving is outside Django's owner checks
    Media-->>Reader: Object bytes
~~~

## Boundaries and controls

| Boundary | From → to | Data and authority crossing | Current control / assumption |
| --- | --- | --- | --- |
| TB-01 | Browser → app | File bytes, filename, content-type header | TinyMCE requires login/POST/CSRF, applies per-file and daily quotas, and allows only raster MIME types and filename extensions. `python scripts/rule_checks.py tinymce-upload-gate` requires `@login_required` and `@require_POST` on `tinymce_upload`. CSRF stays on Django middleware. Its MIME claim still comes from the client header or filename guess. N26 pictures, signed-in profile pictures (`UserProfile.picture`, `upload_to="profile-pictures/"`) and `/feedback/` screenshots are decoded and re-encoded. Shared conversion lives in `gyrinx/images.py`; `n26/core/images.py` wraps it. Artwork uploads require small UTF-8 SVG; inline rendering sanitises the SVG. Pages editor Download-block uploads use the editor gate and CSRF, accept PDF, JPEG, PNG, GIF and WebP files up to 10 MB, and save through `UploadedFile` to the public media store. The same editor upload endpoint also accepts `kind=cover`: covers are decoded with Pillow before storing and must be a still landscape JPEG, PNG or WebP of at least 600 × 315 pixels and at most 16 megapixels, the 10 MB cap still applies, and `validated_cover` requires `src` to be an upload (not a GIF) and a non-empty `alt` up to 512 characters. On publish, `prepare_flatpage_images` builds the 1200 × 630 link preview from the latest revision's cover, which takes priority over article images. Published flatpages enqueue rendition and link-preview generation from stored TinyMCE uploads (`FlatPageImage`, `gyrinx/pages/images.py`, `gyrinx/pages/tasks.py`). |
| TB-03 | App → storage; reader → storage/CDN | Uploaded object becomes a URL-served asset | Production uses GCS; MEDIA_URL points to CDN or direct bucket, querystring_auth=False, and public cache headers. External bucket/CDN access policy is not in this repo. |
| TB-02 | App → database | Owner, filename, content type, held-sheet path | UploadedFile tracks owner and quota. UploadedSheet is limited to one sheet per staff author and sheet kind. New held sheets receive unpredictable per-upload keys; cleanup retains a legacy shared object while another row names it. |

## Failure points

- TinyMCE rejects SVG MIME types and non-raster filename extensions. Its remaining MIME claim is client-controlled, and this path does not decode raster bytes before storage; serving headers and media-origin policy still matter.
- A direct media URL bypasses application permission checks. New held ingest CSVs use unpredictable names, but they remain in the same storage backend as public media and legacy fixed names remain; whether a direct URL can be read anonymously needs deployment verification.
- Before the unique-key change, two staff authors could save the same sheet-type object key. Existing shared references remain possible, so cleanup checks for another row before deleting an object.
- The quota check and save are separate operations, so concurrent uploads may exceed a daily allowance.
