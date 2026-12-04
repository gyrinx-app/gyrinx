---
name: slack-pr-status
description: Mark triage, implementation, open PRs, and merges on Slack messages the user links for Gyrinx work.
---

# Slack PR status

Use only when the user asks for Slack status reactions. Use APIs and preserve
the exact linked message, including a reply's timestamp. In a batch, deduplicate
links and track each message against its own work item and PR.

| Verified milestone | Reaction |
| --- | --- |
| Started triaging | `:eyes:` |
| Started implementation | `:loading:` |
| Opened a non-draft PR or marked it ready for review | `:outbox_tray:` |
| GitHub confirms the associated PR was merged | `:white_check_mark:` |

Use the latest verified milestone. Approval, green CI, and closure without merge
do not count as merged. If a work item needs multiple PRs, wait until all
required PRs merge before using the tick.

Check the linked message for the previous status under the acting Slack
account. Use the existing connector to add the new marker. To remove the
previous one, run `slack-remove-reaction <message-link> <emoji>`. The helper
must be on PATH and configured for the same Slack account as the connector.
Verify the replacement. If the helper is unavailable or the accounts differ,
report the blocker before adding a second status.

Return the resulting status and PR link, when applicable, in the handoff.
Post a Slack reply only when requested.
