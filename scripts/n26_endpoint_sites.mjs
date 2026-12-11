// Inspect code sites without depending on route names being present in JSX.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseSync } from "rolldown/utils";

function parse(file, source) {
    const { program, errors } = parseSync(file, source);
    if (errors.length)
        throw new Error(`Cannot parse ${file}: ${errors[0].message}`);
    return program;
}

function* walk(node, owner = "") {
    const name =
        node.type === "FunctionDeclaration"
            ? node.id?.name
            : node.type === "VariableDeclarator" &&
                node.init?.type === "ArrowFunctionExpression"
              ? node.id.name
              : undefined;
    if (name) owner = owner ? `${owner}.${name}` : name;
    yield [node, owner || "module"];
    for (const value of Object.values(node)) {
        for (const child of Array.isArray(value) ? value : [value]) {
            if (child && typeof child.type === "string")
                yield* walk(child, owner);
        }
    }
}

function staticValue(value) {
    return value?.value ?? value?.expression?.value;
}

function isLocation(receiver) {
    return (
        receiver?.name === "location" || receiver?.property?.name === "location"
    );
}

function optionsMayWrite(options, inherited = false) {
    if (!options) return inherited;
    if (options.type !== "ObjectExpression") return true;
    // Later properties override earlier ones, including methods from a spread.
    for (const property of options.properties.toReversed()) {
        if (property.type === "SpreadElement") return true;
        if (property.computed && property.key.type !== "Literal") return true;
        if ((property.key.name ?? property.key.value) === "method")
            return !["GET", "HEAD"].includes(
                String(staticValue(property.value)).toUpperCase(),
            );
    }
    return inherited;
}

function requestMayWrite(input) {
    if (input?.type !== "NewExpression") return false;
    const name = input.callee.name ?? input.callee.property?.name;
    if (name !== "Request") return false;
    const [source, options] = input.arguments;
    return optionsMayWrite(options, requestMayWrite(source));
}

export function clientSites(file, source) {
    const program = parse(file, source);
    const sites = [];
    const imports = new Map();
    for (const declaration of program.body) {
        for (const spec of declaration.specifiers ?? []) {
            if (spec.imported) imports.set(spec.local.name, spec.imported.name);
        }
    }
    for (const [node, owner] of walk(program)) {
        const add = (kind) => sites.push(`${file}#${owner} ${kind}`);
        if (node.type === "JSXOpeningElement") {
            const attr = (name) =>
                node.attributes.find((a) => a.name?.name === name)?.value;
            const method = attr("method") ?? attr("formMethod");
            const localTag = node.name.name ?? node.name.property?.name;
            const tag = imports.get(localTag) ?? localTag;
            if (
                tag === "NativeFormPage" ||
                tag === "CommandFormPage" ||
                optionsMayWrite(attr("formProps")?.expression) ||
                (method && String(staticValue(method)).toLowerCase() !== "get")
            ) {
                const handler = attr("onSubmit")?.expression;
                add(
                    `form ${tag} ${handler?.name ?? handler?.property?.name ?? (handler ? "inline" : tag === "CommandFormPage" ? "command" : "native")}`,
                );
            }
        }
        if (
            node.type === "AssignmentExpression" &&
            node.left.property?.name === "method" &&
            String(staticValue(node.right)).toLowerCase() === "post"
        )
            add("native form.method");
        if (node.type === "CallExpression") {
            const name =
                imports.get(node.callee.name) ??
                node.callee.name ??
                node.callee.property?.name;
            if (["useWorkflowForm", "postForm"].includes(name)) add(name);
            if (name === "useWorkflowForm") {
                const options = node.arguments[0];
                if (
                    options?.type === "ObjectExpression" &&
                    !options.properties.some(
                        (p) => p.key?.name === "onComplete",
                    ) &&
                    Array.from(walk(options)).some(
                        ([p]) =>
                            p.type === "Property" &&
                            p.key?.name === "kind" &&
                            p.value?.value === "completed",
                    )
                )
                    add("implicit reload");
            }
            if (
                name === "fetch" &&
                optionsMayWrite(
                    node.arguments[1],
                    requestMayWrite(node.arguments[0]),
                )
            )
                add("fetch write");
            if (isLocation(node.callee.object)) {
                const destination = node.arguments[0];
                if (
                    name === "reload" ||
                    (["assign", "replace"].includes(name) &&
                        isLocation(destination?.object) &&
                        ["href", "pathname"].includes(
                            destination.property?.name,
                        ))
                )
                    add("reload");
            }
        }
    }
    return sites;
}

export function playerMounts(file, source) {
    const active = source.replace(
        /{#[\s\S]*?#}|{%\s*comment\s*%}[\s\S]*?{%\s*endcomment\s*%}/g,
        "",
    );
    return Array.from(
        active.matchAll(/{%\s*react_(?:island|host)\s+["']([^"']+)["']/g),
        ([, island]) => ({ site: file + "#" + island, island }),
    );
}

function testExists(reference) {
    const [file, title] = reference.split("::");
    if (!/\.test\.tsx?$/.test(file) || !existsSync(file)) return false;
    const program = parse(file, readFileSync(file, "utf8"));
    return Array.from(walk(program)).some(
        ([node]) =>
            node.type === "CallExpression" &&
            ["test", "it"].includes(node.callee.name) &&
            node.arguments[0]?.value === title,
    );
}

if (
    process.argv[1] &&
    resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
    const root = "n26/frontend";
    const templates = "n26/core/templates";
    const mounts = readdirSync(templates, { recursive: true })
        .filter((f) => f.endsWith(".html"))
        .flatMap((f) =>
            playerMounts(
                templates + "/" + f,
                readFileSync(templates + "/" + f, "utf8"),
            ),
        );
    const playerIslands = new Set(mounts.map((m) => m.island));
    const files = readdirSync(root, { recursive: true }).filter(
        (f) =>
            /^(islands|ui|http|runtime|scenarios)\/.+\.tsx?$/.test(f) &&
            !/\.(test|spec|d)\.tsx?$/.test(f) &&
            (!f.startsWith("islands/") || playerIslands.has(f.split("/")[1])),
    );
    const contracts = JSON.parse(
        readFileSync(root + "/tooling/endpoint-contracts.json", "utf8"),
    );
    const tests = Object.values(contracts)
        .flatMap((c) => [
            c.react_test,
            ...(c.recovery_sites ?? []).map((r) => r.react_test),
        ])
        .filter(testExists);
    const sites = files.flatMap((f) =>
        clientSites(root + "/" + f, readFileSync(root + "/" + f, "utf8")),
    );
    const writingIslands = new Set(
        sites.map((s) => s.match(/\/islands\/([^/]+)\//)?.[1]),
    );
    // A registered root may delegate submission to a shared component.
    const enrolled = new Set(Object.values(contracts).map((c) => c.mount));
    const writeMounts = mounts.filter(
        (m) => writingIslands.has(m.island) || enrolled.has(m.site),
    );
    console.log(
        JSON.stringify({
            sites: sites.sort(),
            mounts: writeMounts.map((m) => m.site),
            tests,
        }),
    );
}
