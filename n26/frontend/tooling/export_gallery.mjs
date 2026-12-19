import {
    existsSync,
    mkdirSync,
    readFileSync,
    readdirSync,
    renameSync,
    writeFileSync,
} from "node:fs";
import { join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { parseSync } from "rolldown/utils";

const frontend = fileURLToPath(new URL("../", import.meta.url));

function* sources() {
    const ui = join(frontend, "ui");
    for (const file of readdirSync(ui, { recursive: true }).sort()) {
        if (
            !/\.tsx$|\bindex\.ts$/.test(file) ||
            /\.(test|spec|d)\.tsx$/.test(file)
        )
            continue;
        yield [
            `n26/frontend/ui/${file.split(sep).join("/")}`,
            readFileSync(join(ui, file), "utf8"),
        ];
    }
}

function documentation(comments, text, start) {
    const doc = comments.findLast((comment) => comment.end <= start);
    if (
        doc?.type !== "Block" ||
        !doc.value.startsWith("*") ||
        text.slice(doc.end, start).trim()
    )
        return "";
    return doc.value.replace(/^[ \t]*\* ?/gm, "").trim();
}

// Keep references as written. Resolving imported types or expanding mapped
// types would require a TypeScript checker.
function collectTypes(node, names) {
    if (!node || typeof node !== "object") return;
    if (node.type === "TSTypeReference" && node.typeName.type === "Identifier")
        names.add(node.typeName.name);
    for (const child of Object.values(node)) collectTypes(child, names);
}

function addComponents(gallery, entries, source, text) {
    const { program, errors, comments } = parseSync(source, text);
    if (errors.length)
        throw new Error(`Cannot parse ${source}: ${errors[0].message}`);

    const modulePath = source
        .replace(/^n26\/frontend\//, "")
        .replace(/(?:\/index)?\.tsx?$/, "");
    const types = new Map();
    for (const item of program.body) {
        // Islands import from ui or ui/reorder when the public entry exports the component.
        if (
            item.type === "ExportNamedDeclaration" &&
            /\/index\.tsx?$/.test(source)
        ) {
            for (const spec of item.specifiers) {
                if (spec.exportKind !== "type" && item.exportKind !== "type")
                    entries.set(spec.exported.name, modulePath);
            }
        }
        const decl = item.declaration ?? item;
        if (
            decl.type === "TSTypeAliasDeclaration" ||
            decl.type === "TSInterfaceDeclaration"
        )
            types.set(decl.id.name, item);
    }

    for (const item of program.body) {
        const fn = item.declaration;
        if (
            item.type !== "ExportNamedDeclaration" ||
            fn?.type !== "FunctionDeclaration" ||
            !/^[A-Z]/.test(fn.id.name)
        )
            continue;
        const doc = documentation(comments, text, item.start);
        if (/(?:^|\s)@internal\b/.test(doc)) continue;
        const name = fn.id.name;
        if (Object.hasOwn(gallery, name))
            throw new Error(
                `Duplicate ${name} in ${source} and ${gallery[name].source}`,
            );
        const names = new Set();
        collectTypes(fn.typeParameters, names);
        collectTypes(fn.params, names);
        collectTypes(fn.returnType, names);
        // Iterating a Set also visits newly added names. This follows local
        // props through nested types and stops when a type refers to itself.
        const definitions = [];
        for (const key of names) {
            const type = types.get(key);
            if (!type) continue;
            definitions.push(text.slice(type.start, type.end));
            collectTypes(type, names);
        }
        gallery[name] = {
            source,
            module: modulePath,
            line: text.slice(0, item.start).split("\n").length,
            signature: text.slice(item.start, fn.body.start).trimEnd(),
            doc,
            types: definitions,
        };
    }
}

export function gallerySignatures(files = sources()) {
    const gallery = {};
    const entries = new Map();
    for (const [source, text] of files)
        addComponents(gallery, entries, source, text);
    for (const [name, api] of Object.entries(gallery))
        api.module = entries.get(name) ?? api.module;
    return gallery;
}

if (
    process.argv[1] &&
    resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
    const directory = join(frontend, "generated");
    const path = join(directory, "gallery.json");
    const content = JSON.stringify(gallerySignatures(), null, 2) + "\n";
    if (!existsSync(path) || readFileSync(path, "utf8") !== content) {
        mkdirSync(directory, { recursive: true });
        // The staff gallery can read the previous build during a watch rebuild.
        const temporary = `${path}.${process.pid}.tmp`;
        writeFileSync(temporary, content);
        renameSync(temporary, path);
    }
}
