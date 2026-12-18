import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import valueParser from "postcss-value-parser";
import { parseSync } from "rolldown/utils";
import { scanHooks } from "./check_n26_react_hooks.mjs";

const islands = "n26/frontend/islands";
const frontend = "n26/frontend";
const productionPath =
    /^n26\/frontend\/(?:islands|ui|runtime|http|scenarios)\/.+\.(?:ts|tsx)$/;
const baselinePath = "n26/frontend/tooling/design-baseline.json";
const adoptableRules = new Set(["layout", "hook-deps"]);

const guidance = {
    heading: "Use FormSection or a shared heading component.",
    typography:
        "Use a shared text role or the enclosing component's text slot.",
    "literal-colour": "Use a theme token or a shared component variant.",
    control: "Use the matching shared UI control.",
    overlay: "Use a shared Dialog or Menu.",
    "menu-trigger":
        'Use ActionMenu’s default trigger or trigger="inline-ellipsis" for compact rows.',
    feedback: "Use Alert or the matching shared status component.",
    layout: "Use the shared layout component for this recipe.",
    "import-boundary": "Use the island's own modules or shared frontend APIs.",
    "icon-name": "Give the icon-only control an aria-label or aria-labelledby.",
    "hook-order": "Call Hooks in the same order on each render.",
    "hook-deps": "Review which values the Hook uses and when it needs to run.",
};

const layoutRecipes = new Map([
    ["space-y-1", 'Stack spacing="tight"'],
    ["space-y-2", 'Stack spacing="compact"'],
    ["space-y-3", "Stack"],
    ["space-y-4", 'Stack spacing="roomy"'],
    ["space-y-5", 'Stack spacing="generous"'],
    ["space-y-6", 'Stack spacing="spacious"'],
    ["space-y-8", 'Stack spacing="page"'],
    ["flex flex-wrap gap-2 items-center", "InlineGroup"],
    ["flex flex-wrap gap-2", 'InlineGroup variant="stretch"'],
    ["flex flex-wrap gap-3 items-center", 'InlineGroup variant="roomy"'],
    ["flex flex-wrap gap-3 items-center justify-between", "SplitRow"],
]);

const stackElements = new Set([
    "div",
    "section",
    "form",
    "fieldset",
    "ul",
    "dl",
]);
const stackWrapperUtility = /^(?:min-w-0|w-full|m[trblxy]-(?:[1-9]|1[0-2]))$/;
const iconControls = new Set(["Button", "ButtonLink", "Link", "button", "a"]);

function finding(path, line, rule, details, signature) {
    return {
        rule,
        path,
        line,
        fingerprint: createHash("sha256")
            .update(JSON.stringify(signature))
            .digest("hex")
            .slice(0, 16),
        details,
    };
}

const typographyUtility =
    /^(?:font-|leading-|-?tracking-|text-(?!(?:left|right|center|justify|start|end|wrap|nowrap|balance|pretty|ellipsis|clip)$)|\[(?:font(?:-[\w-]+)?|line-height|letter-spacing|color|text-transform):|(?:italic|not-italic|uppercase|lowercase|capitalize|normal-case)$)/;
const typographyProperty =
    /^(?:font(?:[A-Z].*)?|lineHeight|letterSpacing|color|textTransform)$/;

// Text colours already belong to the typography rule. An arbitrary length,
// CSS variable or SVG fragment reference can be a legitimate utility.
const colourUtility =
    /^(?:(?:bg|border(?:-[xysetrbl])?|ring(?:-offset)?|outline|accent|fill|stroke|decoration|caret|divide|from|via|to)-\[(?:color:)?|\[(?:background(?:-image)?|border(?:-top|-right|-bottom|-left|-(?:inline|block)(?:-start|-end)?)?|outline|fill|stroke)(?:-color)?:)(.+?)\](?:\/.*)?$/;
const colourProperty =
    /^(?:background(?:Image)?|border(?:Top|Right|Bottom|Left|(?:Inline|Block)(?:Start|End)?)?|outline|fill|stroke|[a-z]\w*Color)$/;

function tokenFallback(node) {
    const comma = node.nodes.findIndex(
        (n) => n.type === "div" && n.value === ",",
    );
    return comma < 0 ? null : node.nodes.slice(comma + 1);
}

// A relative colour can use channels of its origin inside math functions.
// Numbers in calc(l * .8) change a channel without specifying a fixed value.
function dependsOnTokenOrChannel(node, relative) {
    if (node.type === "word") {
        // The parser keeps products like l*1.2 together inside clamp().
        return (
            relative &&
            node.value
                .split("*")
                .some((part) => /^(?:[rgbhslwacxyz]|alpha)$/i.test(part))
        );
    }
    if (node.type !== "function") return false;
    const args = /^(?:var|attr|env)$/i.test(node.value)
        ? tokenFallback(node)
        : node.nodes;
    return !args || args.some((n) => dependsOnTokenOrChannel(n, relative));
}

// A token for the opacity leaves the colour channels fixed. Conversely,
// rgb(var(--brand) / 50%) and rgba(var(--brand), .5) only set opacity.
function literalChannel(nodes, inherited = false) {
    const tokens = nodes.filter(
        (n) => n.type !== "space" && n.type !== "comment",
    );
    // literalColour checks the origin itself, including nested colours.
    const from = tokens[0]?.value.toLowerCase() === "from";
    const relative = from || inherited;
    const args = from ? tokens.slice(2) : tokens;
    const commas = args.filter((n) => n.type === "div" && n.value === ",");
    const alpha =
        args.find((n) => n.type === "div" && n.value === "/") ??
        (commas.length === 3 || commas.length === 1 ? commas.at(-1) : null);
    for (const arg of args) {
        if (arg === alpha) break;
        if (arg.type === "word" && valueParser.unit(arg.value)) return true;
        if (arg.type !== "function") continue;
        if (arg.value.toLowerCase() === "var") {
            const fallback = tokenFallback(arg);
            if (fallback && literalChannel(fallback, relative)) return true;
        } else if (!dependsOnTokenOrChannel(arg, relative)) return true;
    }
    return false;
}

function literalColour(value) {
    // Inspect gradient stops and var() fallbacks separately. A token can supply
    // the channels of a colour function, or just the width of a fixed border.
    function fixed(node) {
        if (node.type === "word")
            return /^#(?:[\da-f]{3,4}|[\da-f]{6}|[\da-f]{8})$/i.test(
                node.value,
            );
        if (node.type !== "function" || node.value.toLowerCase() === "url")
            return false;
        if (
            !node.unclosed &&
            /^(?:rgba?|hsla?|hwb|oklab|oklch|lab|lch|color)$/i.test(
                node.value,
            ) &&
            literalChannel(node.nodes)
        )
            return true;
        return node.nodes.some(fixed);
    }
    return valueParser(value).nodes.some(fixed);
}

// Tailwind variants end at top-level colons. Selectors and arbitrary values
// can contain their own colons.
function utilityName(token) {
    let depth = 0;
    let start = 0;
    for (let index = 0; index < token.length; index += 1) {
        const char = token[index];
        if (char === "\\") index += 1;
        else if (char === "[" || char === "(") depth += 1;
        else if (char === "]" || char === ")") depth -= 1;
        else if (char === ":" && depth === 0) start = index + 1;
    }
    return token.slice(start);
}

const functionScope =
    /^(?:Program|FunctionDeclaration|FunctionExpression|ArrowFunctionExpression)$/;
const lexicalScope =
    /^(?:Program|BlockStatement|FunctionDeclaration|FunctionExpression|ArrowFunctionExpression|ForStatement|ForInStatement|ForOfStatement|SwitchStatement|CatchClause)$/;

function* bindingNames(pattern) {
    if (!pattern) return;
    switch (pattern.type) {
        case "Identifier":
            yield pattern.name;
            break;
        case "AssignmentPattern":
            yield* bindingNames(pattern.left);
            break;
        case "RestElement":
            yield* bindingNames(pattern.argument);
            break;
        case "ObjectPattern":
            for (const property of pattern.properties) {
                yield* bindingNames(property.value ?? property);
            }
            break;
        case "ArrayPattern":
            for (const element of pattern.elements)
                yield* bindingNames(element);
            break;
    }
}

export function scan(path, content) {
    const { program, errors } = parseSync(path, content);
    if (errors.length)
        throw new Error(`Cannot parse ${path}: ${errors[0].message}`);
    const findings = [];
    const review = new Map();
    const flagReview = (node, attribute) =>
        review.set(`${node.start}:${attribute}`, {
            path,
            line: location(node),
            attribute,
        });
    const parents = new WeakMap();
    const scopes = new Map();
    const absent = { type: "Literal", value: undefined };
    const inIsland = path.startsWith(`${islands}/`);
    const location = (node) => content.slice(0, node.start).split("\n").length;

    function walk(node, fn) {
        fn(node);
        for (const value of Object.values(node)) {
            for (const child of Array.isArray(value) ? value : [value]) {
                if (child && typeof child.type === "string") {
                    parents.set(child, node);
                    walk(child, fn);
                }
            }
        }
    }

    function scope(node, kinds = lexicalScope) {
        for (
            let parent = parents.get(node);
            parent;
            parent = parents.get(parent)
        ) {
            if (kinds.test(parent.type)) return parent;
        }
    }

    function bind(owner, pattern, value) {
        for (const name of bindingNames(pattern)) {
            if (!scopes.has(owner)) scopes.set(owner, new Map());
            scopes.get(owner).set(name, value);
        }
    }

    walk(program, (node) => {
        if (node.type === "VariableDeclarator") {
            const { kind } = parents.get(node);
            const owner = scope(
                node,
                kind === "var" ? functionScope : lexicalScope,
            );
            const value =
                kind === "const" && node.id.type === "Identifier"
                    ? node.init
                    : undefined;
            bind(owner, node.id, value);
        }
        if (node.type === "ImportDeclaration")
            for (const { local } of node.specifiers)
                bind(scope(node), local, undefined);
        for (const param of node.params ?? []) bind(node, param);
        if (node.type === "CatchClause") bind(node, node.param);
    });

    function lookup(node, fallback) {
        for (let owner = scope(node); owner; owner = scope(owner)) {
            const bindings = scopes.get(owner);
            if (bindings?.has(node.name)) return bindings.get(node.name);
        }
        return fallback;
    }

    function localValue(node) {
        const seen = new Set();
        while (node && !seen.has(node)) {
            seen.add(node);
            if (node.type === "Identifier")
                node = lookup(
                    node,
                    node.name === "undefined" ? absent : undefined,
                );
            else if (
                node.type === "UnaryExpression" &&
                node.operator === "void"
            )
                return absent;
            else if (
                node.type === "JSXExpressionContainer" ||
                node.type === "ParenthesizedExpression" ||
                node.type === "TSAsExpression" ||
                node.type === "TSSatisfiesExpression"
            )
                node = node.expression;
            else return node;
        }
    }

    function attributes(node) {
        const attrs = new Map();
        function unresolved() {
            // A spread may replace any earlier prop. Later explicit props are still known.
            attrs.clear();
            flagReview(node, "spread");
        }

        function spread(expression, seen = new Set()) {
            const object = localValue(expression);
            if (
                !object ||
                object.type !== "ObjectExpression" ||
                seen.has(object)
            ) {
                unresolved();
                return;
            }
            const parents = new Set([...seen, object]);
            for (const property of object.properties) {
                if (property.type === "SpreadElement") {
                    spread(property.argument, parents);
                } else {
                    const name = property.computed
                        ? localValue(property.key)?.value
                        : (property.key.name ?? property.key.value);
                    if (typeof name === "string")
                        attrs.set(name, property.value);
                    else unresolved();
                }
            }
        }

        for (const attr of node.attributes) {
            if (attr.type === "JSXAttribute")
                attrs.set(attr.name.name, attr.value);
            else spread(attr.argument);
        }
        return attrs;
    }

    function staticString(value) {
        if (value?.type === "TemplateLiteral" && !value.expressions.length)
            return value.quasis[0].value.cooked;
        if (typeof value?.value === "string") return value.value;
    }

    function hasName(attrs, name) {
        if (!attrs.get(name)) return false;
        const value = localValue(attrs.get(name));
        const text = staticString(value);
        return text === undefined ? value?.type !== "Literal" : !!text.trim();
    }

    function iconMayHaveName(icon) {
        if (icon.name.name !== "Icon") return false;
        const attrs = attributes(icon);
        return (
            hasName(attrs, "label") ||
            (!attrs.has("label") && review.has(`${icon.start}:spread`))
        );
    }

    function isBlankChild(child) {
        if (child.type === "JSXText") return !child.value.trim();
        if (child.type !== "JSXExpressionContainer") return false;
        if (child.expression.type === "JSXEmptyExpression") return true;
        const value = localValue(child.expression);
        return (
            staticString(value)?.trim() === "" ||
            (value?.type === "Literal" &&
                [null, undefined, true, false].includes(value.value))
        );
    }

    // Visit possible string values, excluding condition expressions.
    function strings(node, emit, unknown, css = false, seen = new Set()) {
        if (!node || seen.has(node)) return;
        const parents = new Set([...seen, node]);
        const next = (child) => strings(child, emit, unknown, css, parents);
        switch (node.type) {
            case "Literal":
                if (typeof node.value === "string") emit(node.value);
                break;
            case "JSXExpressionContainer":
            case "ParenthesizedExpression":
            case "TSAsExpression":
            case "TSSatisfiesExpression":
                next(node.expression);
                break;
            case "ConditionalExpression":
                next(node.consequent);
                next(node.alternate);
                break;
            case "ArrayExpression":
                node.elements.forEach(next);
                break;
            case "TemplateLiteral": {
                if (node.expressions.length) unknown();
                const parts = node.quasis.map(
                    ({ value }) => value.cooked ?? value.raw,
                );
                if (!css) {
                    parts.forEach(emit);
                    node.expressions.forEach(next);
                    break;
                }
                // Keep interpolated SVG references inside url(). Check each
                // alternative in place without multiplying conditional branches.
                const slots = node.expressions.map((expr) => {
                    const value = localValue(expr);
                    return typeof value?.value === "number"
                        ? String(value.value)
                        : staticString(value);
                });
                function render(index, value) {
                    let text = parts[0];
                    for (const [i, slot] of slots.entries()) {
                        text +=
                            i === index ? value : (slot ?? "var(--dynamic)");
                        text += parts[i + 1];
                    }
                    return text;
                }
                emit(render());
                node.expressions.forEach((expr, i) => {
                    if (slots[i] === undefined)
                        strings(
                            expr,
                            (value) => emit(render(i, value)),
                            unknown,
                            css,
                            parents,
                        );
                });
                break;
            }
            case "LogicalExpression":
                if (node.operator !== "&&") next(node.left);
                next(node.right);
                break;
            case "Identifier": {
                const value = lookup(node);
                if (value) next(value);
                else unknown();
                break;
            }
            case "CallExpression":
                if (/^(?:cx|cn|clsx|classNames)$/.test(node.callee.name ?? ""))
                    node.arguments.forEach(next);
                else unknown();
                break;
            case "ObjectExpression":
                for (const property of node.properties) {
                    const key = property.key?.name ?? property.key?.value;
                    if (!property.computed && typeof key === "string")
                        emit(key);
                    else unknown();
                }
                break;
            default:
                unknown();
        }
    }

    // A later property replaces earlier values. Merge the remaining possible
    // values per key so independent conditional spreads never multiply branches.
    function styleProperties(
        expression,
        unknown,
        initial = new Map(),
        seen = new Set(),
    ) {
        const value = localValue(expression);
        if (!value || seen.has(value)) {
            unknown();
            return initial;
        }
        const parents = new Set([...seen, value]);
        const resolve = (child, start = initial) =>
            styleProperties(child, unknown, start, parents);
        function merge(left, right) {
            const result = new Map(left);
            for (const [name, values] of right)
                result.set(
                    name,
                    new Set([...(left.get(name) ?? []), ...values]),
                );
            return result;
        }
        if (value.type === "ConditionalExpression")
            return merge(resolve(value.consequent), resolve(value.alternate));
        if (value.type === "LogicalExpression")
            return merge(
                value.operator === "&&" ? initial : resolve(value.left),
                resolve(value.right),
            );
        if (
            value.type === "Literal" &&
            (value.value == null || value.value === false)
        )
            return initial;
        if (value.type !== "ObjectExpression") {
            unknown();
            return initial;
        }
        let result = new Map(initial);
        for (const property of value.properties) {
            if (property.type === "SpreadElement") {
                result = resolve(property.argument, result);
                continue;
            }
            const name = property.computed
                ? staticString(localValue(property.key))
                : (property.key.name ?? property.key.value);
            if (typeof name === "string")
                result.set(name, new Set([property.value]));
            else unknown();
        }
        return result;
    }

    function add(rule, node, details) {
        const identity = node.attributes
            .filter((attribute) =>
                ["id", "name", "aria-label"].includes(attribute.name?.name),
            )
            .map(({ name, value }) => [name.name, value?.value])
            .sort();
        const directText = parents
            .get(node)
            ?.children?.filter((child) => child.type === "JSXText")
            .map((child) => child.value.trim().replace(/\s+/g, " "))
            .filter(Boolean);
        const signature = [
            node.name.name ?? content.slice(node.name.start, node.name.end),
            identity,
            rule === "heading" ? directText : undefined,
            details,
        ];
        findings.push(finding(path, location(node), rule, details, signature));
    }

    function checkImport(node) {
        if (
            ![
                "ImportDeclaration",
                "ExportNamedDeclaration",
                "ExportAllDeclaration",
                "ImportExpression",
            ].includes(node.type)
        )
            return;
        const specifier = staticString(node.source);
        if (typeof specifier !== "string" || !specifier.startsWith(".")) return;
        const target = normalize(`${dirname(path)}/${specifier}`);
        const island = path.startsWith(`${islands}/`)
            ? path.split("/")[3]
            : null;
        const targetIsland = target.startsWith(`${islands}/`)
            ? target.split("/")[3]
            : null;
        if (
            target.startsWith(`${frontend}/tooling/`) ||
            (island && target.startsWith(`${frontend}/generated/`)) ||
            (targetIsland && targetIsland !== island)
        ) {
            findings.push(
                finding(
                    path,
                    location(node),
                    "import-boundary",
                    [specifier],
                    [target],
                ),
            );
        }
    }

    function visit(node) {
        checkImport(node);
        if (node.type === "JSXOpeningElement") {
            const tag =
                node.name.name ?? content.slice(node.name.start, node.name.end);
            if (!inIsland && !iconControls.has(tag)) return;
            const attrs = attributes(node);
            if (iconControls.has(tag)) {
                const spreadMaySupplyName =
                    review.has(`${node.start}:spread`) &&
                    (!attrs.has("aria-label") || !attrs.has("aria-labelledby"));
                const children = (parents.get(node)?.children ?? []).filter(
                    (child) => !isBlankChild(child),
                );
                const icon =
                    children.length === 1 && children[0].openingElement;
                if (
                    icon &&
                    (icon.name.name === "Icon" || icon.name.name === "Glyph") &&
                    !spreadMaySupplyName &&
                    !hasName(attrs, "aria-label") &&
                    !hasName(attrs, "aria-labelledby") &&
                    !iconMayHaveName(icon)
                )
                    add("icon-name", node, [tag]);
            }
            if (!inIsland) return;
            if (tag === "ActionMenu") {
                const chevrons = new Set();
                strings(
                    attrs.get("trigger"),
                    (value) => {
                        if (value === "chevron" || value === "inline-chevron")
                            chevrons.add(value);
                    },
                    () => {},
                );
                if (chevrons.size)
                    add("menu-trigger", node, [...chevrons].sort());
            }
            const roles = new Set();
            strings(
                attrs.get("role"),
                (value) => roles.add(value),
                () => {},
            );
            if (/^h[1-6]$/.test(tag) || roles.has("heading")) {
                add("heading", node, [
                    roles.has("heading") ? "role=heading" : tag,
                ]);
            }
            const inputType = localValue(attrs.get("type"))?.value;
            if (
                /^(button|input|select|textarea)$/.test(tag) &&
                !(tag === "input" && inputType === "hidden")
            ) {
                add("control", node, [tag, inputType ?? ""]);
            }
            if (
                tag === "dialog" ||
                roles.has("dialog") ||
                roles.has("alertdialog") ||
                roles.has("menu")
            ) {
                add("overlay", node, [...roles].sort());
            }
            if (
                roles.has("alert") ||
                roles.has("status") ||
                attrs.has("aria-live")
            ) {
                add("feedback", node, [...roles].sort());
            }
            const overrides = new Set();
            const colours = new Set();
            strings(
                attrs.get("className"),
                (value) => {
                    for (const token of value.split(/\s+/)) {
                        const utility = utilityName(token).replace(
                            /^!|!$/g,
                            "",
                        );
                        if (typographyUtility.test(utility))
                            overrides.add(token);
                        const colour = colourUtility.exec(utility)?.[1];
                        if (
                            colour &&
                            literalColour(colour.replaceAll("_", " "))
                        )
                            colours.add(token);
                    }
                },
                () => flagReview(node, "className"),
            );
            const style = attrs.get("style");
            if (style) {
                const unknown = () => flagReview(node, "style");
                for (const [name, values] of styleProperties(style, unknown)) {
                    if (typographyProperty.test(name))
                        overrides.add(`style.${name}`);
                    if (!colourProperty.test(name)) continue;
                    for (const alternative of values)
                        strings(
                            alternative,
                            (value) => {
                                if (literalColour(value.trim()))
                                    colours.add(`style.${name}`);
                            },
                            unknown,
                            true,
                        );
                }
            }
            if (overrides.size) add("typography", node, [...overrides].sort());
            if (colours.size) add("literal-colour", node, [...colours].sort());

            if (
                stackElements.has(tag) &&
                !node.selfClosing &&
                !attrs.has("role") &&
                !attrs.has("aria-live") &&
                !attrs.has("style") &&
                !node.attributes.some(
                    (attribute) => attribute.type === "JSXSpreadAttribute",
                )
            ) {
                const classes = staticString(
                    localValue(attrs.get("className")),
                );
                if (typeof classes === "string") {
                    const tokens = classes.trim().split(/\s+/).sort();
                    const recipe = tokens.join(" ");
                    const layout = tokens
                        .filter((token) => !stackWrapperUtility.test(token))
                        .join(" ");
                    const component =
                        layoutRecipes.get(recipe) ??
                        (layout.startsWith("space-y-")
                            ? layoutRecipes.get(layout)
                            : undefined);
                    if (
                        component &&
                        (tag === "div" || layout.startsWith("space-y-"))
                    )
                        add("layout", node, [
                            tag === "div"
                                ? component
                                : `${component} as="${tag}"`,
                            recipe,
                        ]);
                }
            }
        }
    }

    walk(program, visit);
    return { findings, review: [...review.values()] };
}

function key({ rule, path, fingerprint }) {
    return `${rule} ${path} ${fingerprint}`;
}

export function counts(findings) {
    const result = {};
    for (const finding of findings) {
        const id = key(finding);
        result[id] = (result[id] ?? 0) + 1;
    }
    return Object.fromEntries(
        Object.entries(result).sort(([left], [right]) =>
            left.localeCompare(right, "en"),
        ),
    );
}

export function compare(current, baseline) {
    return {
        added: Object.entries(current).filter(
            ([id, count]) => count > (baseline[id] ?? 0),
        ),
        stale: Object.entries(baseline).filter(
            ([id, count]) => count > (current[id] ?? 0),
        ),
    };
}

function tally(values) {
    const totals = {};
    for (const value of values) totals[value] = (totals[value] ?? 0) + 1;
    return totals;
}

function scanFile(path, source) {
    const result = scan(path, source);
    const lines = source.split("\n");
    for (const { rule, line, message } of scanHooks(path, source)) {
        result.findings.push(
            finding(
                path,
                line,
                rule,
                [message],
                [message, lines[line - 1]?.trim()],
            ),
        );
    }
    return result;
}

function baselineGrowth(candidate, previous, baseSha) {
    const inherited = new Map();
    return compare(candidate, previous).added.filter(([id, count]) => {
        const match = /^(\S+) (.+) [a-f0-9]{16}$/.exec(id);
        if (!match || previous[id]) return true;
        const [, rule, path] = match;
        if (!adoptableRules.has(rule) || !productionPath.test(path))
            return true;
        if (!inherited.has(path)) {
            const tracked = execFileSync(
                "git",
                ["ls-tree", "-r", "--name-only", baseSha, "--", path],
                { encoding: "utf8" },
            ).trim();
            const source =
                tracked === path
                    ? execFileSync("git", ["show", `${baseSha}:${path}`], {
                          encoding: "utf8",
                      })
                    : "";
            inherited.set(path, counts(scanFile(path, source).findings));
        }
        return count > (inherited.get(path)[id] ?? 0);
    });
}

function main() {
    const [mode = "--check"] = process.argv.slice(2);
    const files = readdirSync(frontend, { recursive: true })
        .map((path) => `${frontend}/${path}`)
        .filter(
            (path) =>
                productionPath.test(path) &&
                !/\.(?:test|spec|d)\.tsx?$/.test(path),
        )
        .sort();
    const scans = files.map((path) =>
        scanFile(path, readFileSync(path, "utf8")),
    );
    const findings = scans.flatMap((result) => result.findings);
    const review = scans.flatMap((result) => result.review);
    const current = counts(findings);
    if (mode === "--report") {
        const byWorkflowAndRule = {};
        for (const { path, rule } of findings) {
            const workflow = path.startsWith(`${islands}/`)
                ? path.split("/")[3]
                : `shared/${path.split("/")[2]}`;
            const rules = (byWorkflowAndRule[workflow] ??= {});
            rules[rule] = (rules[rule] ?? 0) + 1;
        }
        console.log(
            JSON.stringify(
                {
                    filesScanned: files.length,
                    filesWithFindings: new Set(findings.map(({ path }) => path))
                        .size,
                    total: findings.length,
                    byRule: tally(findings.map(({ rule }) => rule)),
                    byWorkflowAndRule,
                    reviewCount: review.length,
                    findings,
                    review,
                },
                null,
                2,
            ),
        );
        return;
    }
    if (mode === "--capture") {
        writeFileSync(baselinePath, JSON.stringify(current, null, 2) + "\n", {
            flag: "wx",
        });
        return;
    }
    const baseline = JSON.parse(readFileSync(baselinePath, "utf8"));
    const baseSha = process.env.N26_DESIGN_BASE_SHA;
    const adoptCoverage =
        mode === "--adopt-coverage" || mode === "--adopt-layout";
    if (adoptCoverage && !baseSha)
        throw new Error(`${mode} requires N26_DESIGN_BASE_SHA.`);
    if (baseSha) {
        if (!/^[a-f0-9]{40}$/.test(baseSha))
            throw new Error("Expected a full base commit SHA.");
        const baseFiles = execFileSync(
            "git",
            ["ls-tree", "--name-only", baseSha, "--", baselinePath],
            { encoding: "utf8" },
        );
        if (baseFiles.trim()) {
            const previous = JSON.parse(
                execFileSync("git", ["show", `${baseSha}:${baselinePath}`], {
                    encoding: "utf8",
                }),
            );
            const growth = baselineGrowth(
                adoptCoverage ? current : baseline,
                previous,
                baseSha,
            );
            for (const [id, count] of growth) {
                console.error(
                    `Baseline grew: ${id} (${previous[id] ?? 0} → ${count}).`,
                );
                process.exitCode = 1;
            }
        } else if (adoptCoverage) {
            throw new Error(
                "Expected an N26 design baseline in the target commit.",
            );
        }
    }
    if (adoptCoverage) {
        if (!process.exitCode)
            writeFileSync(
                baselinePath,
                JSON.stringify(current, null, 2) + "\n",
            );
        return;
    }
    const { added, stale } = compare(current, baseline);
    console.log(
        `${findings.length} findings across ${files.length} production TS/TSX files. ${review.length} dynamic expressions for review.`,
    );
    console.log(tally(findings.map(({ rule }) => rule)));
    const addedKeys = new Set(added.map(([id]) => id));
    for (const finding of findings.filter((item) => addedKeys.has(key(item)))) {
        const { path, line, rule, details } = finding;
        console.error(
            `${path}:${line} [${rule}] ${details.join(", ")}. ${guidance[rule]}`,
        );
    }
    if (mode === "--prune" && !added.length && !process.exitCode) {
        writeFileSync(baselinePath, JSON.stringify(current, null, 2) + "\n");
    } else if (mode !== "--check" && mode !== "--prune") {
        throw new Error(`Unknown mode: ${mode}`);
    } else if (added.length || stale.length) {
        if (stale.length)
            console.error(
                `${stale.length} stale baseline entries. Run npm run lint:n26-design -- --prune after clearing new findings.`,
            );
        process.exitCode = 1;
    }
}

if (
    process.argv[1] &&
    fileURLToPath(import.meta.url) === resolve(process.argv[1])
)
    main();
