---
name: pr-screenshots
description: Capture, attach, and verify visual evidence for Gyrinx pull requests. Use when changing rendered UI, including copy, or when creating, rewriting, or marking ready a PR with rendered UI changes or existing visual evidence.
---

# PR screenshots

Include a visible `Visual evidence` section in the body of every draft or
review-ready PR that changes rendered UI. This covers N23 and N26 pages, React
islands, authoring screens, and design-system components, including small and
copy-only changes. The same requirement applies in local and cloud sessions.
Capture the rendered UI even when automated tests cover the change.

## Choose useful evidence

- For a static change, capture **before and after** by default. Use the merge
  base with the PR's target branch for the before capture and the proposed
  version for the after capture.
- Use a focused after screenshot when new UI has no meaningful before state.
  If the before state exists but you cannot render it, show the after state
  and explain the specific blocker in the PR.
- Capture multiple viewports only when responsive behaviour changed.
- Use a short video (about 5–15 seconds) when the interaction is the change.
- Do not capture every manual test step. Choose the smallest set that helps review.
- Use synthetic or local data. Check images for personal data, credentials, tokens,
  private campaign details, and debug output before uploading them.

## Lay out evidence for review

For a comparison, capture a matched pair: the same viewport, zoom, theme and crop,
with the same pixel size. Keep fixture data and UI state consistent except for
the change being demonstrated. Crop to the changed area with enough surrounding
context to understand it; keep the detail readable.

Default to a side-by-side Markdown table with `Before` and `After` columns.
Crop to a readable pair where practical. Captures around 450px wide or less,
such as menus, cards or mobile views, usually fit side by side.

```markdown
## Visual evidence

| Before | After |
| --- | --- |
| ![Equipment menu before](./screenshots/equipment/before.png) | ![Equipment menu after](./screenshots/equipment/after.png) |
```

When the pair needs more width to stay readable, stack the images under
separate headings and explain what to look at in each capture.

```markdown
## Visual evidence

### Before

Equipment actions wrap onto a second line.

![Gang equipment before](./screenshots/equipment/before.png)

### After

Equipment actions fit beside the heading.

![Gang equipment after](./screenshots/equipment/after.png)
```

Keep screenshots and videos visible in the PR body. Keep videos outside tables
and alone in their paragraph so they play correctly. Only capture metadata or
lengthy supporting notes belong in a collapsed `<details>` block below the
evidence.

## Capture locally

Load the `dev-server` skill, start the worktree server, and exercise the real UI.
Browser tooling may save a capture directly. For a named Django URL, the helper is:

```bash
.codex/run.sh python scripts/screenshot.py core:campaign \
  --args <campaign-id> \
  --after \
  --output-dir screenshots/<task>
```

N26 is included without a Django URL namespace. Use the bare name
(`authoring-create`), not `n26:authoring-create`. The helper strips a leading
`n26:` if you pass one. Keep real namespaces such as `core:` and
`designsystem:`.

```bash
.codex/run.sh python scripts/screenshot.py authoring-create \
  --args pickable \
  --after \
  --output-dir screenshots/<task>
```

The helper uses the worktree's `DJANGO_PORT` and mints a local staff session for
`agent` by default. `screenshots/` is gitignored: it is staging, not the durable
home of the review evidence.

### Local CLI handoff

Screenshots do not render in a local CLI terminal. After capturing them, give the
user a clickable Markdown link to their **parent directory using its full absolute
path**, for example:

```markdown
[Open the screenshot folder](/absolute/path/to/worktree/screenshots/task/)
```

`scripts/screenshot.py` prints `Screenshot folder: <absolute path>` after a run;
use that exact directory in the link. Link the folder rather than listing several
individual files so the user can browse the whole capture set.

## Cloud agent sessions

Cursor cloud agents open PRs through Cursor's GitHub integration, not always
through `gh`, and the `scripts/screenshot.py` / `.codex/run.sh` helpers are
local-only. In a cloud agent:

1. Run the app (`dev-server` skill; the `dev-server` terminal in
   `.cursor/environment.json`) and capture with the desktop browser or
   Playwright. Save files under `/opt/cursor/artifacts/<task>/before.png` and
   `after.png` (or a video), so Cursor attaches them as run artifacts.
2. Write the `## Visual evidence` section exactly as above. Default to a
   Before/After table for a screenshot comparison. Stack a wide pair, use an
   after-only capture when there is no meaningful before state, and keep a
   video in its own paragraph outside any table. Use the heading
   `Visual evidence`, not `Screenshots`.
3. Artifacts embed inline only when the owner has enabled **Post artifacts to
   GitHub** in the Cloud Agents dashboard. If the published body shows plain
   `cursor.com/agents/...` links instead of images, say so in the section and
   attach with `gh pr edit --attach` when `gh --version` is 2.99 or newer and
   the token has write access.

## Attach to the PR

Check `gh pr create --help` or `gh pr edit --help` for `--attach`. It uploads local
images and videos and rewrites matching Markdown image paths. Use the paths from
the table example in the body file and pass each matching file to `--attach`.

```bash
gh pr create --title "..." --body-file /tmp/pr-body.md \
  --attach ./screenshots/equipment/before.png \
  --attach ./screenshots/equipment/after.png
```

Add `--draft` when creating a draft. Use `gh pr edit` for an existing PR,
including a draft you are preparing for review.

```bash
gh pr edit <number> --body-file /tmp/pr-body.md \
  --attach ./screenshots/equipment/before.png \
  --attach ./screenshots/equipment/after.png
```

Videos use the same attachment flag. Put the uploaded video URL in its own
paragraph outside the table.

When rewriting a PR body, read the existing body for attachments. Preserve
current screenshot and video URLs and replace captures that no longer match
the UI.

Verify the published body.

```bash
gh pr view <number> --json body --jq .body
```

The body should contain GitHub-hosted attachment URLs in place of local paths.
An attachment error can leave the PR saved with only some uploads. Check the
published body and add any missing files to that PR. Use GitHub's browser
uploader if the CLI lacks `--attach` or cannot upload the files.

Check the rendered PR to confirm that both images appear in their table cells
and remain readable, or that the video plays. Make this check before marking an
existing draft ready for review. If capture or upload is blocked, explain the specific limitation in
the PR's `Visual evidence` section and include any evidence you can publish.
Give the user the local artifact path if you captured files you could not upload.
Never commit generated screenshots or videos.
