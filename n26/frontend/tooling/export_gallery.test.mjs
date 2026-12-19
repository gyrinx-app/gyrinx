import assert from "node:assert/strict";
import { test } from "node:test";
import { gallerySignatures } from "./export_gallery.mjs";

const file = "n26/frontend/ui/Choices.tsx";

test("keeps exact signatures and the directly referenced local types", () => {
    const signature = `export function Choices<T extends Option>({
    as: Element = "ul",
    options = [],
}: Props<T> & { selected?: Option }): ReactNode`;
    const option = "interface Option { label: string }";
    const props = 'export type Props<T> = { as?: "ul"; options: T[] };';
    const text = `import type { ReactNode } from "react";
${option}
/**
 * Choose a café ☕.
 * Supports multiple selections.
 */
${signature} {
    const items: Internal = [];
    return <Element>{options.length}</Element>;
}
${props}
type Internal = Option[];
`;
    assert.deepEqual(gallerySignatures([[file, text]]), {
        Choices: {
            source: file,
            module: "ui/Choices",
            line: 7,
            signature,
            doc: "Choose a café ☕.\nSupports multiple selections.",
            types: [option, props],
        },
    });
});

test("ignores helpers, private functions, re-exports and unrelated comments", () => {
    const text = `/** For the helper. */
export function useState() {}
function Private() {}
/** @internal Only used inside ui. */
export function PrivateIcon() { return <svg /> }
export { Card } from "./Card";
export const Scope = createContext(null);
/** A divider. */
export function Divider() { return <hr />; }
// No documentation.
export function Icon() { return <svg />; }`;
    const gallery = gallerySignatures([[file, text]]);
    assert.deepEqual(Object.keys(gallery), ["Divider", "Icon"]);
    assert.equal(gallery.Divider.doc, "A divider.");
    assert.equal(gallery.Icon.doc, "");
    assert.equal(gallery.Icon.signature, "export function Icon()");
    assert.deepEqual(gallery.Icon.types, []);
});

test("follows nested props in the same file and stops at cycles", () => {
    const row = "export type Row = { child?: Row; label: string };";
    const props = "type Props = { rows: Row[] };";
    const source = [
        row,
        props,
        "export function Table(props: Props) { return null; }",
    ].join("\n");
    const gallery = gallerySignatures([[file, source]]);
    assert.deepEqual(gallery.Table.types, [props, row]);
});

test("fails on malformed input or ambiguous component names", () => {
    assert.throws(
        () => gallerySignatures([[file, "export function Broken({"]]),
        /Cannot parse .*Choices\.tsx/,
    );
    const card = "export function Card() {}";
    assert.throws(
        () =>
            gallerySignatures([
                [file, card],
                ["Other.tsx", card],
            ]),
        /Duplicate Card.*Other\.tsx.*Choices\.tsx/,
    );
});

test("discovers core, direct module and optional reorder components", () => {
    const gallery = gallerySignatures();
    assert.ok(!gallery.Glyph);
    assert.ok(
        gallery.ActionMenu.types.some((type) =>
            type.includes("type ActionMenuItem ="),
        ),
    );
    assert.equal(gallery.Button.source, "n26/frontend/ui/Button.tsx");
    assert.match(gallery.Button.signature, /ButtonAppearance/);
    for (const api of [gallery.Button, gallery.ButtonLink]) {
        assert.equal(api.module, "ui");
        assert.ok(
            api.types.some((type) => type.includes("type ButtonLinkSize =")),
        );
        assert.ok(
            api.types.some((type) => type.includes("type ButtonLinkVariant =")),
        );
    }
    assert.equal(gallery.ActionMenu.module, "ui");
    assert.equal(gallery.ReorderItem.module, "ui/reorder");
    assert.equal(gallery.PickList.module, "ui/PickList");
    assert.match(gallery.ActionMenu.types[0], /type ActionMenuProps/);
    assert.equal(gallery.PickList.source, "n26/frontend/ui/PickList.tsx");
    assert.equal(
        gallery.ReorderItem.source,
        "n26/frontend/ui/reorder/Reorder.tsx",
    );
    assert.equal(gallery.useWorkflowForm, undefined);
});
