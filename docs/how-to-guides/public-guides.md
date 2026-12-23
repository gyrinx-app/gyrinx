# Publish a guide for search engines and AI agents

Gyrinx generates the sitemap, agent directory and Markdown from the current
site’s public content on each request. Saving an eligible page is enough.

## Publish a guide

1. In Django admin, create a flat page on the Gyrinx site. Use a stable URL
   ending in a slash, such as `/help/n26/printing/`. Check that each parent
   page exists and is public so readers can reach the guide from the help
   tree. The parent title also helps distinguish editions in search results.
2. Name the task in the title. Use the introduction to summarise what the
   reader can do and which edition it applies to. Gyrinx uses the introduction
   for the page description and falls back to the body when it is empty.
3. Start sections with level-two headings. Write the instructions as text so
   they also work without screenshots or embedded content.
4. Leave the template name blank. For public pages, leave registration
   unchecked and omit group visibility rules. **Visibility applies to each
   page separately.** Restricting a parent leaves public children accessible.

## Check the result

Open the guide signed out. Confirm the HTML address appears in
`/sitemap.xml` and the Markdown address in `/llms.txt`. For the example above,
open `/help/n26/printing/index.md` and check the steps and links. The HTML
page is the canonical source.

If a guide is missing, check the site and visibility settings, then check
whether an application route already handles that URL. Custom templates and
paths excluded by the general crawler rules stay out of both directories.
To withdraw a guide, restrict the page itself and check that its Markdown
address returns 404. External indexes may keep earlier copies.

The sitemap also lists every live changelog entry. The agent directory links
to the ten latest entries and the full changelog. Archiving an entry removes
it from both directories.
