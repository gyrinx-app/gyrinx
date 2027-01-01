import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import { parseSync } from "rolldown/utils";
import { isFrontendSource } from "./n26_frontend_source.mjs";

// ui still contains product components. Report the directory boundary so
// reviewers can distinguish those edits from changes to shared primitives.
export function area(path) {
    if (
        path.startsWith("n26/designsystem/") ||
        path.startsWith("n26/core/templates/cotton/") ||
        path.startsWith("n26/frontend/ui/") ||
        path.startsWith("n26/frontend/tooling/export_") ||
        /^n26\/frontend\/islands\/(gallery(-[^/]+)?|[^/]+-(demo|lab))\//.test(
            path,
        )
    )
        return "Design system";
    if (!path.startsWith("n26/frontend/")) return null;
    if (
        /^n26\/frontend\/(generated|test|tooling|http|runtime|pixel-texture)\//.test(
            path,
        ) ||
        !/\.tsx?$/.test(path)
    )
        return "Other frontend";
    return "Application";
}

function attributes(path, source) {
    const { program, errors } = parseSync(path, source);
    if (errors.length) throw new Error(`Cannot parse ${path}`);
    const sites = [];
    function visit(node) {
        if (node.type === "JSXOpeningElement") {
            const tag = source.slice(node.name.start, node.name.end);
            for (const attr of node.attributes) {
                const name =
                    attr.type === "JSXSpreadAttribute"
                        ? "spread"
                        : attr.name.name;
                if (
                    attr.type !== "JSXSpreadAttribute" &&
                    !/(?:[cC]lassNames?|^style)$/.test(name)
                )
                    continue;
                sites.push({
                    key: tag + " " + source.slice(attr.start, attr.end),
                    name,
                    line: source.slice(0, attr.start).split("\n").length,
                });
            }
        }
        for (const value of Object.values(node)) {
            for (const child of Array.isArray(value) ? value : [value]) {
                if (typeof child?.type === "string") visit(child);
            }
        }
    }
    visit(program);
    return sites;
}

export function additions(path, before, after, oldPath = path) {
    const counts = new Map();
    for (const { key } of attributes(oldPath, before))
        counts.set(key, (counts.get(key) ?? 0) + 1);
    return attributes(path, after).filter(({ key }) => {
        const remaining = counts.get(key);
        if (!remaining) return true;
        counts.set(key, remaining - 1);
        return false;
    });
}

export function report(changes, read) {
    const groups = new Map();
    let styling = 0,
        spreads = 0;
    for (const { oldPath, path, deleted } of changes) {
        const group = area(path);
        if (!group) continue;
        if (!groups.has(group)) groups.set(group, []);
        const details = [];
        if (!deleted && group === "Application" && isFrontendSource(path)) {
            const before =
                oldPath && area(oldPath) === group && isFrontendSource(oldPath)
                    ? read("base", oldPath)
                    : "";
            for (const { name, line } of additions(
                path,
                before,
                read("head", path),
                oldPath ?? path,
            )) {
                if (name === "spread") spreads++;
                else styling++;
                details.push(`${name} L${line}`);
            }
        }
        const safePath = path.replace(/[^\w ./-]/g, "?");
        if (deleted) details.push("deleted");
        groups
            .get(group)
            .push(
                `- \`${safePath}\`${details.length ? " — " + details.join(", ") : ""}`,
            );
    }
    const app = groups.has("Application"),
        design = groups.has("Design system");
    let scope = "No application or design system changes";
    if (app && design) scope = "Mixed application and design system";
    else if (app) scope = "Application";
    else if (design) scope = "Design system";
    return [
        "## N26 React · " + scope,
        "",
        `New or changed styling attributes: **${styling}**. JSX spreads to review: **${spreads}**.`,
        "",
        "Advisory only. Counts compare explicit JSX attributes within each production application file. Spreads may carry styles. The design system includes all of ui/, including shared product components.",
        ...(app && design
            ? [
                  "",
                  "Consider splitting the shared change from its consumers, or explain why they need to ship together.",
              ]
            : []),
        ...Array.from(
            groups,
            ([group, rows]) => "\n### " + group + "\n\n" + rows.join("\n"),
        ),
        "",
    ].join("\n");
}

const git = (...args) => execFileSync("git", args, { encoding: "utf8" });
export function parseChanges(diff) {
    // Keep both paths for ownership changes, even across the frontend boundary.
    const paths = diff.split("\0");
    const changes = [];
    for (let i = 0; i < paths.length - 1;) {
        const status = paths[i++],
            path = paths[i++];
        if (status.startsWith("R")) {
            const next = paths[i++];
            if (area(path) !== area(next))
                changes.push({ path, deleted: true });
            changes.push({ path: next, oldPath: path });
        } else
            changes.push({
                path,
                oldPath: status === "A" ? null : path,
                deleted: status === "D",
            });
    }
    return changes;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
    const base = process.argv[2];
    const changes = parseChanges(
        git("diff", "--name-status", "-z", "--find-renames", base, "HEAD"),
    );
    const output = report(changes, (side, path) =>
        git("show", (side === "base" ? base : "HEAD") + ":" + path),
    );
    console.log(output);
    if (process.env.GITHUB_STEP_SUMMARY)
        appendFileSync(process.env.GITHUB_STEP_SUMMARY, output);
}
