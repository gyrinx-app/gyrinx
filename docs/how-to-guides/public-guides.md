# Publish a guide for search engines and AI agents

Gyrinx generates the sitemap, agent directory and Markdown from the current
site’s public content on each request. The public site updates when you
publish. [Saving a draft](page-drafts.md) leaves the public guide as it is.

## Publish a guide

1. Open **Content management → Pages → New page**. Choose a stable URL
   ending in a slash, such as `/help/n26/printing/`. Check that each parent
   page exists and is public so readers can reach the guide from the help
   tree. The parent title also helps distinguish editions in search results.
2. Name the task in the title. Open with what the reader can do and which
   edition the guide covers.
3. Start sections with level-two headings. Write the instructions as text so
   they also work without screenshots or embedded content.
4. Choose **Publish…**, enter the path and select **Everyone**. Choose
   **Publish page**. Check the audience of each page separately when you
   update existing guides. Restricting a parent leaves public children
   accessible.
5. To set a separate description, return to **Pages**, open the guide’s
   **Page settings** and fill in **Introduction**. This appears above the
   guide and in the page description. If you leave it empty, Gyrinx uses
   the body for the description.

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
