import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { compare, counts, scan } from "./check_n26_design.mjs";
import { scanHooks } from "./check_n26_react_hooks.mjs";

const path = "n26/frontend/islands/test-workflow/Feature.tsx";

test("keeps production islands independent of other islands and build inputs", () => {
    const { findings } = scan(
        path,
        `
        import { Button } from "../../ui";
        import { ReorderItem } from "../../ui/reorder";
        import { Component } from "./Component";
        import type { Props } from "../other-workflow/types";
        export { recipes } from "../../tooling/recipes";
        const legacy = import("../../generated/cotton.json");
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details[0]]),
        [
            ["import-boundary", "../other-workflow/types"],
            ["import-boundary", "../../tooling/recipes"],
            ["import-boundary", "../../generated/cotton.json"],
        ],
    );
    const shared = scan(
        "n26/frontend/ui/Layout.tsx",
        `
        import cotton from "../generated/cotton.json";
        export * from "../islands/test-workflow/Feature";
    `,
    );
    assert.equal(shared.findings.length, 1);
});

test("requires accessible names on controls whose only child is a decorative icon", () => {
    const { findings } = scan(
        path,
        `
        const row = (attrs) => <>
            <Button aria-label="Remove"><Icon name="remove" /></Button>
            <ButtonLink aria-labelledby="edit"><Glyph name="edit" /></ButtonLink>
            <Button><Icon name="edit" label="Edit" /></Button>
            <Button><Icon name="edit" /><span className="sr-only">Edit</span></Button>
            <Button {...attrs}><Icon name="edit" /></Button>
            <Button title="Remove"><Icon name="remove" /></Button>
            <Button aria-label=""><Icon name="remove" /></Button>
            <Button aria-label={\` \`}><Icon name="remove" /></Button>
            <Button>{/* Empty JSX expression */}<Icon name="remove" /></Button>
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule }) => rule),
        ["icon-name", "icon-name", "icon-name", "icon-name"],
    );
    const shared = scan(
        "n26/frontend/ui/Toolbar.tsx",
        '<Button><Glyph name="remove" /></Button>',
    );
    assert.deepEqual(
        shared.findings.map(({ rule }) => rule),
        ["icon-name"],
    );
});

test("checks static template imports for forbidden dependencies", () => {
    const { findings } = scan(
        path,
        [
            "const invalid = import(`../../generated/cotton.json`);",
            "const valid = import(`./Component`);",
        ].join("\n"),
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details]),
        [["import-boundary", ["../../generated/cotton.json"]]],
    );
});

test("reports a statically absent name but accepts dynamic names", () => {
    const { findings } = scan(
        path,
        `
        const missing = undefined;
        const absent = void 0;
        const Row = ({ dynamic }) => <>
            <Button aria-label={undefined}><Icon name="edit" /></Button>
            <Button aria-labelledby={void 0}><Glyph name="edit" /></Button>
            <Button aria-label={missing}><Icon name="edit" /></Button>
            <Button aria-label={absent}><Icon name="edit" /></Button>
            <Button><Icon name="edit" label={undefined} /></Button>
            <Button aria-label={dynamic}><Icon name="edit" /></Button>
        </>;
        const WithShadow = (undefined) =>
            <Button aria-label={undefined}><Icon name="edit" /></Button>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule }) => rule),
        Array(5).fill("icon-name"),
    );
});

test("reviews unknown Icon spreads and checks known labels", () => {
    const { findings, review } = scan(
        path,
        `
        const named = { name: "edit", label: "Edit" };
        const unnamed = { name: "edit", label: "" };
        const Row = ({ iconProps }) => <>
            <Button><Icon {...iconProps} /></Button>
            <Button><Icon {...iconProps} label={undefined} /></Button>
            <Button><Icon {...named} /></Button>
            <Button><Icon {...unnamed} /></Button>
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, line }) => [rule, line]),
        [
            ["icon-name", 6],
            ["icon-name", 8],
        ],
    );
    assert.deepEqual(
        review.map(({ attribute, line }) => [attribute, line]),
        [
            ["spread", 5],
            ["spread", 6],
        ],
    );
});

test("checks icon-only controls when explicit props override unknown spreads", () => {
    const { findings, review } = scan(
        path,
        `
        const Row = (attrs) => <>
            <Button {...attrs} aria-label=""><Icon name="edit" /></Button>
            <Button aria-label="" aria-labelledby="" {...attrs}><Icon name="edit" /></Button>
            <Button {...attrs} aria-label="" aria-labelledby=""><Icon name="edit" /></Button>
            <Button {...attrs} aria-label="Edit" aria-labelledby=""><Icon name="edit" /></Button>
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, line }) => [rule, line]),
        [["icon-name", 5]],
    );
    assert.deepEqual(
        review.map(({ attribute, line }) => [attribute, line]),
        [3, 4, 5, 6].map((line) => ["spread", line]),
    );
});

test("ignores statically blank or non-rendering children alongside a decorative icon", () => {
    const { findings } = scan(
        path,
        `
        const padding = " ";
        const Row = ({ text }) => <>
            <Button><Icon name="edit" />{" "}</Button>
            <Button><Icon name="edit" />{padding}</Button>
            <Button><Icon name="edit" />{\` \`}</Button>
            <Button><Icon name="edit" />{null}</Button>
            <Button><Icon name="edit" />{false}</Button>
            <Button><Icon name="edit" />{true}</Button>
            <Button><Icon name="edit" />{undefined}</Button>
            <Button><Icon name="edit" />{void 0}</Button>
            <Button><Icon name="edit" />{0}</Button>
            <Button><Icon name="edit" />{" Edit "}</Button>
            <Button><Icon name="edit" />{\`Edit\`}</Button>
            <Button><Icon name="edit" />{text}</Button>
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, line }) => [rule, line]),
        [4, 5, 6, 7, 8, 9, 10, 11].map((line) => ["icon-name", line]),
    );
});

test("runs the React Hooks rules on TypeScript and JSX source", () => {
    const diagnostics = scanHooks(
        path,
        `
        import { useEffect, useState } from "react";
        export function Panel({ open }: { open: boolean }) {
            if (open) useState(false);
            useEffect(() => { console.log(open); }, []);
            return <div />;
        }
    `,
    );
    assert.deepEqual(
        diagnostics.map(({ rule }) => rule),
        ["hook-order", "hook-deps"],
    );
});

test("runs the React Hooks rules on .ts with an angle-bracket assertion", () => {
    const diagnostics = scanHooks(
        "n26/frontend/islands/test-workflow/useInput.ts",
        `
        import { useEffect } from "react";
        export function useInput(event: Event) {
            const input = <HTMLInputElement>event.target;
            useEffect(() => { console.log(input.value); }, []);
        }
    `,
    );
    assert.deepEqual(
        diagnostics.map(({ rule }) => rule),
        ["hook-deps"],
    );
});

test("recognizes shared components, layout utilities and hidden form fields", () => {
    const { findings, review } = scan(
        path,
        `
        const Page = () => <FormSection title="Crew">
            <div className="grid gap-4 md:text-left text-balance">
                <Button type="submit">Save</Button>
                <input type="hidden" name="csrfmiddlewaretoken" />
                <input type={"hidden"} name="intent" />
            </div>
        </FormSection>;
    `,
    );
    assert.deepEqual(findings, []);
    assert.deepEqual(review, []);
});

test("finds heading semantics and composed typography overrides", () => {
    const { findings, review } = scan(
        path,
        `
        const style = { fontSize: 13 };
        const titleClass = "text-lg";
        const Page = ({ compact }) => <>
            <h2 className={cx(titleClass, compact && "dark:font-semibold", {
                "md:text-[13px]": compact,
            })}>Crew</h2>
            <div role={"heading"} aria-level={3} style={style}>Fighters</div>
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details]),
        [
            ["heading", ["h2"]],
            ["typography", ["dark:font-semibold", "md:text-[13px]", "text-lg"]],
            ["heading", ["role=heading"]],
            ["typography", ["style.fontSize"]],
        ],
    );
    assert.deepEqual(review, []);
});

test("island colours use tokens instead of literal Tailwind fills and borders", () => {
    const { findings } = scan(
        path,
        `
        const border = "dark:hover:border-[#fefefe]";
        const Page = ({ selected }) => <>
            <div className={cx(border, selected && "bg-[rgb(0_0_0)]/80")} />
            <div className="[&:focus]:ring-[oklch(50%_0.2_45)]! [background-color:#abc]" />
            <div className="bg-surface border-box-border accent-[var(--color-accent)]" />
            <div className="bg-[rgb(var(--channel)_/_0.5)] dark:ring-[color:var(--ring)]" />
            <div className="bg-[url(#pattern)] bg-[length:1rem_1rem] ring-[3px]" />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details]),
        [
            [
                "literal-colour",
                ["bg-[rgb(0_0_0)]/80", "dark:hover:border-[#fefefe]"],
            ],
            [
                "literal-colour",
                [
                    "[&:focus]:ring-[oklch(50%_0.2_45)]!",
                    "[background-color:#abc]",
                ],
            ],
        ],
    );
});

test("distinguishes literal inline fills from player colours and token references", () => {
    const { findings, review } = scan(
        path,
        `
        const red = " #f00 ";
        const Page = ({ house, active }) => <>
            <div style={{ backgroundColor: red, borderTopColor: "hsl(0 20% 50%)" }} />
            <div style={{ background: "var(--color-surface)", borderColor: house.colour }} />
            <svg style={{ fill: "url(#gradient)", stroke: "currentColor" }} />
            <div style={{ backgroundColor: active ? "#fff" : house.colour }} />
            <div style={{ border: "1px solid #f00" }} />
            <div className="hover:[border-top-color:#abc] bg-[color(display-p3_1_0_0)]" />
            <div className="border-[length:2px] bg-[url(#abc)] outline-[var(--ring)]" />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details]),
        [
            [
                "literal-colour",
                ["style.backgroundColor", "style.borderTopColor"],
            ],
            ["literal-colour", ["style.backgroundColor"]],
            ["literal-colour", ["style.border"]],
            [
                "literal-colour",
                [
                    "bg-[color(display-p3_1_0_0)]",
                    "hover:[border-top-color:#abc]",
                ],
            ],
        ],
    );
    assert.equal(review.length, 2);
});

test("finds fixed colours beside tokens and inside gradients without flagging URLs", () => {
    const { findings, review } = scan(
        path,
        `
        const Page = () => <>
            <div style={{ border: "var(--width) solid #f00", outlineColor: "var(--line, #fff)" }} />
            <div className="[border:var(--width)_solid_#f00] bg-[#fff]/[0.5]" />
            <div style={{ background: "linear-gradient(#fff,#000)", backgroundImage: "linear-gradient(var(--accent), rgb(30 50 70))" }} />
            <div className="bg-[linear-gradient(#fff,#000)] bg-[linear-gradient(var(--ink),oklch(55%_0.3_20))]" />
            <div style={{ background: "url(#abc) var(--surface)", fill: "url('#fff')", stroke: "var(--ink)" }} />
            <div className="bg-[linear-gradient(var(--ink),var(--surface))] bg-[url(#aaa)]" />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [
            ["style.border", "style.outlineColor"],
            ["[border:var(--width)_solid_#f00]", "bg-[#fff]/[0.5]"],
            ["style.background", "style.backgroundImage"],
            [
                "bg-[linear-gradient(#fff,#000)]",
                "bg-[linear-gradient(var(--ink),oklch(55%_0.3_20))]",
            ],
        ],
    );
    assert.deepEqual(review, []);
});

test("checks colour channels separately from opacity and relative colours", () => {
    const { findings, review } = scan(
        path,
        `
        const Page = () => <>
            <div className="bg-[rgb(240_0_0_/_var(--alpha))] ring-[rgba(0,0,0,var(--opacity))]" />
            <div style={{ backgroundColor: "hsl(0 10% 80% / var(--fade))", borderInlineStart: "1px solid #fff" }} />
            <div style={{ fill: "rgb(var(--red) 0 0)", stroke: "rgb(var(--rgb, 12 24 48))" }} />
            <div style={{ background: "linear-gradient(var(--surface), color(display-p3 1 0 0 / var(--fade)))" }} />
            <div style={{ background: "rgb(from currentColor r g b / 50%)", outlineColor: "hsl(from var(--line) h s l)" }} />
            <div style={{ background: "rgba(var(--brand), .4)", borderColor: "rgb(var(--r) var(--g) var(--b) / 40%)" }} />
            <div className="bg-[oklch(var(--brand)_/_0.5)] border-[color(display-p3_var(--channels))]" />
            <div className="[border-block-end:1px_solid_#abc]" />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ line, details }) => [line, details]),
        [
            [
                3,
                [
                    "bg-[rgb(240_0_0_/_var(--alpha))]",
                    "ring-[rgba(0,0,0,var(--opacity))]",
                ],
            ],
            [4, ["style.backgroundColor", "style.borderInlineStart"]],
            [5, ["style.fill", "style.stroke"]],
            [6, ["style.background"]],
            [10, ["[border-block-end:1px_solid_#abc]"]],
        ],
    );
    assert.deepEqual(review, []);
});

test("checks fixed output channels in relative colours", () => {
    const { findings, review } = scan(
        path,
        `
        const Page = () => <>
            <div style={{ backgroundColor: "rgb(from currentColor 255 0 0 / 1)" }} />
            <div className="bg-[rgb(from_currentColor_255_0_0_/_var(--alpha))]" />
            <div style={{ stroke: "color(from var(--accent) display-p3 1 0 0)", fill: "rgb(from var(--ink) calc(255 - 10) g b)" }} />
            <div style={{ background: "oklch(from var(--ink) calc(l*0.8) c h)", outlineColor: "color(from var(--accent) display-p3 r g b)" }} />
            <div className="bg-[rgb(from_currentColor_r_g_b_/_0.25)]" />
            <div style={{ fill: "rgb(from currentColor clamp(0, calc(r * 1.2), 255) g b)", stroke: "rgb(from var(--ink) calc(r + var(--boost)) g b)" }} />
            <div style={{ background: "rgb(from #fff r g b)", outlineColor: "rgb(from var(--brand) r 25 b)" }} />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ line, details }) => [line, details]),
        [
            [3, ["style.backgroundColor"]],
            [4, ["bg-[rgb(from_currentColor_255_0_0_/_var(--alpha))]"]],
            [5, ["style.fill", "style.stroke"]],
            [9, ["style.background", "style.outlineColor"]],
        ],
    );
    assert.deepEqual(review, []);
});

test("preserves inherited channels through grouped math and token fallbacks", () => {
    const { findings, review } = scan(
        path,
        `
        const Page = () => <>
            <div style={{ fill: "rgb(from var(--ink) var(--red, calc(r * .8)) g b)" }} />
            <div style={{ stroke: "rgb(from var(--ink) calc((r*1.1) + 10) g b)" }} />
            <div className="bg-[oklch(from_var(--ink)_clamp(0,l*1.2,1)_c_h)]" />
            <div className="ring-[rgb(from_var(--ink)_var(--red,var(--base,calc(r*.8)))_g_b)]" />
            <div style={{ fill: "rgb(from currentColor calc(var(--r, 255)) calc(var(--g, 0)) calc(var(--b, 0)))" }} />
            <div style={{ stroke: "rgb(from currentColor calc(var(--factor, 1) * r) g b)" }} />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ line, details }) => [line, details]),
        [[7, ["style.fill"]]],
    );
    assert.deepEqual(review, []);
});

test("leaves interpolated player colour channels for review", () => {
    const { findings, review } = scan(
        path,
        "const Page = ({ house }) => <div style={{ backgroundColor: `rgb(${house.red} ${house.green} ${house.blue})` }} />;",
    );
    assert.deepEqual(findings, []);
    assert.equal(review.length, 1);
});

test("checks interpolated colours in their CSS context", () => {
    const { findings, review } = scan(
        path,
        [
            'const ref = "#abc";',
            "const Page = ({ active, source }) => <>",
            '    <svg style={{ fill: `url(${ref})`, stroke: `url(${active ? "#fff" : source})` }} />',
            "    <div style={{ background: `url(${source}) #abc` }} />",
            '    <div style={{ border: `1px solid ${active ? "#fff" : "var(--ink)"}` }} />',
            "    <div style={{ backgroundColor: `${ref}` }} />",
            "    <div style={{ fill: `rgb(${255} ${0} ${0} / ${source})` }} />",
            "</>;",
        ].join("\n"),
    );
    assert.deepEqual(
        findings.map(({ line, details }) => [line, details]),
        [
            [4, ["style.background"]],
            [5, ["style.border"]],
            [6, ["style.backgroundColor"]],
            [7, ["style.fill"]],
        ],
    );
    assert.equal(review.length, 5);
});

test("checks each possible style object and leaves unknown values for review", () => {
    const { findings, review } = scan(
        path,
        `
        const active = { borderColor: "#fff" };
        const Page = ({ selected, style }) => <>
            <div style={selected ? active : { background: "#000" }} />
            <div style={selected && active} />
            <div style={style || { fill: "#abc" }} />
            <div style={{ ...active, stroke: "var(--ink)" }} />
            <div style={selected ? { stroke: "var(--ink)" } : undefined} />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [
            ["style.background", "style.borderColor"],
            ["style.borderColor"],
            ["style.fill"],
            ["style.borderColor"],
        ],
    );
    assert.equal(review.length, 1);
});

test("checks known computed keys and flags unknown style keys for review", () => {
    const { findings, review } = scan(
        path,
        `
        const key = "backgroundColor";
        const Page = ({ name }) => <>
            <div style={{ ["color"]: "#fff", [key]: "#123" }} />
            <div style={{ [name]: "#fff", fill: "var(--ink)" }} />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details]),
        [
            ["typography", ["style.color"]],
            ["literal-colour", ["style.backgroundColor"]],
        ],
    );
    assert.equal(review.length, 1);
});

test("checks only the final style values for each spread alternative", () => {
    const { findings, review } = scan(
        path,
        `
        const base = { backgroundColor: "#fff" };
        const themed = { backgroundColor: "var(--color-surface)" };
        const Page = ({ selected }) => <>
            <div style={{ ...base, backgroundColor: "var(--color-surface)" }} />
            <div style={{ ...base, ...themed }} />
            <div style={{ ...base, ...(selected ? themed : { backgroundColor: "currentColor" }) }} />
            <div style={{ ...base, ...(selected && themed) }} />
            <div style={{ ...themed, ...base }} />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ line, details }) => [line, details]),
        [
            [8, ["style.backgroundColor"]],
            [9, ["style.backgroundColor"]],
        ],
    );
    assert.deepEqual(review, []);
});

test("checks both CSS properties when React can update them independently", () => {
    // React writes only changed properties on rerender. An unchanged
    // shorthand can mask the initial literal but leave the next one visible.
    const { findings, review } = scan(
        path,
        `
        const Page = ({ selected }) => <>
            <div style={{ backgroundColor: selected ? "#abc" : "#fff", background: "var(--surface)" }} />
            <div style={{ border: selected ? "1px solid #abc" : "1px solid #fff", borderColor: "var(--edge)" }} />
            <div style={{ ...{ backgroundColor: "#abc" }, backgroundColor: "var(--surface)" }} />
            <div style={{ border: "1px solid", borderColor: "var(--edge)" }} />
        </>;
        `,
    );
    assert.deepEqual(
        findings.map(({ line, details }) => [line, details]),
        [
            [3, ["style.backgroundColor"]],
            [4, ["style.border"]],
        ],
    );
    assert.deepEqual(review, []);
});

test("requires the dots-and-chevron trigger for feature action menus", () => {
    const { findings } = scan(
        path,
        `
        const compact = "inline-chevron";
        const Page = ({ narrow }) => <>
            <ActionMenu trigger="chevron" />
            <ActionMenu trigger={narrow ? compact : "ellipsis"} />
            <ActionMenu />
            <ActionMenu trigger="inline-ellipsis" />
            <Disclosure trigger="chevron" />
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details]),
        [
            ["menu-trigger", ["chevron"]],
            ["menu-trigger", ["inline-chevron"]],
        ],
    );
});

test("requires shared components for exact static layout recipes", () => {
    const { findings } = scan(
        path,
        `
        const roomy = "space-y-4";
        const Page = ({ open, props }) => <>
            <div className="space-y-3"><Field /><Field /></div>
            <div className={roomy}><Card /><Card /></div>
            <div className="gap-2 items-center flex flex-wrap"><Button /><Button /></div>
            <Stack spacing="roomy"><Card /><Card /></Stack>
            <InlineGroup><Button /><Button /></InlineGroup>
            <div className="grid gap-4 md:grid-cols-2"><Card /><Card /></div>
            <div className="space-y-3 sm:space-y-4"><Field /><Field /></div>
            <div className={open ? "space-y-3" : "space-y-4"}><Field /><Field /></div>
            <div {...props} className="space-y-3"><Field /><Field /></div>
            <section className="space-y-3" aria-labelledby="title"><Card /><Card /></section>
            <form className="space-y-5" action="/save" method="post"><Field /><Button /></form>
            <ul className="space-y-2"><Item /><Item /></ul>
            <div className="flex flex-wrap items-center justify-between gap-3"><Label /><Button /></div>
            <div className="flex flex-wrap gap-2"><Label /><Button /></div>
            <div className="space-y-2 relative"><Card /><Card /></div>
            <fieldset className="min-w-0 space-y-6"><Field /><Field /></fieldset>
            <div className="mt-3 space-y-3"><Field /><Field /></div>
            <div className="min-w-0 space-y-2 md:space-y-4"><Field /></div>
            <form className="flex flex-wrap items-center gap-3"><Field /><Button /></form>
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule, details }) => [rule, details[0]]),
        [
            ["layout", "Stack"],
            ["layout", 'Stack spacing="roomy"'],
            ["layout", "InlineGroup"],
            ["layout", 'Stack as="section"'],
            ["layout", 'Stack spacing="generous" as="form"'],
            ["layout", 'Stack spacing="compact" as="ul"'],
            ["layout", "SplitRow"],
            ["layout", 'InlineGroup variant="stretch"'],
            ["layout", 'Stack spacing="spacious" as="fieldset"'],
            ["layout", "Stack"],
        ],
    );
});

test("respects lexical scope and inventories unresolved style expressions", () => {
    const { findings, review } = scan(
        path,
        `
        const classes = "font-bold";
        const Outer = () => <p className={classes} />;
        const Inner = (classes) => <p className={` +
            "`text-sm ${classes}`" +
            `} style={remoteStyle} />;
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [["font-bold"], ["text-sm"]],
    );
    assert.deepEqual(
        review.map(({ attribute }) => attribute),
        ["className", "style"],
    );
});

test("retains typography utilities after bracketed variants", () => {
    const { findings, review } = scan(
        path,
        `
        <p className="data-[state=open]:text-lg aria-[checked=true]:font-bold min-[480px]:text-sm [&:has([open])]:leading-[1.2] dark:[color:var(--ink)] data-[state=open]:text-left [padding:2px]" />;
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [
            [
                "[&:has([open])]:leading-[1.2]",
                "aria-[checked=true]:font-bold",
                "dark:[color:var(--ink)]",
                "data-[state=open]:text-lg",
                "min-[480px]:text-sm",
            ],
        ],
    );
    assert.deepEqual(review, []);
});

test("loop-local declarations leave outer class bindings available", () => {
    const { findings } = scan(
        path,
        `
        function Page(items) {
            const classes = "text-lg";
            for (const classes of items) consume(classes);
            for (const classes in items) consume(classes);
            for (const classes = "grid"; check(classes); ) break;
            return <p className={classes} />;
        }
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [["text-lg"]],
    );
});

test("retains typed CSS variable shorthands", () => {
    const { findings, review } = scan(
        path,
        `
        <p className="text-(length:--size) hover:text-(color:--tone) dark:[color:var(--surface)] gap-(length:--gap)" />;
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [
            [
                "dark:[color:var(--surface)]",
                "hover:text-(color:--tone)",
                "text-(length:--size)",
            ],
        ],
    );
    assert.deepEqual(review, []);
});

test("finds emphasis, case and signed tracking utilities", () => {
    const { findings } = scan(
        path,
        `
        <p className="italic md:not-italic dark:uppercase! !lowercase group-hover:-tracking-[0.05em] text-left! inline-grid"
           style={{ textTransform: "capitalize" }} />;
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [
            [
                "!lowercase",
                "dark:uppercase!",
                "group-hover:-tracking-[0.05em]",
                "italic",
                "md:not-italic",
                "style.textTransform",
            ],
        ],
    );
});

test("destructured parameters and declarations shadow outer constants", () => {
    const { findings, review } = scan(
        path,
        `
        const classes = "text-lg";
        const ObjectParameter = ({ classes = "" }) => <p className={classes} />;
        const ArrayParameter = ([classes]) => <p className={classes} />;
        const RestParameter = (...classes) => <p className={classes} />;
        function LocalDeclaration(props) {
            const { nested: [classes] } = props;
            return <p className={classes} />;
        }
        const Outer = () => <p className={classes} />;
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [["text-lg"]],
    );
    assert.equal(review.length, 4);
});

test("examines known JSX spreads in order and inventories unresolved spreads", () => {
    const { findings, review } = scan(
        path,
        `
        const shared = { className: "text-lg" };
        const Page = (unknown) => <>
            <p {...shared} />
            <p {...shared} className="text-left" />
            <p className="font-bold" {...unknown} />
            <p {...unknown} className="font-semibold" />
            <input {...{ type: "hidden" }} />
            <p {...{ style: { fontSize: 12 } }} />
            <p {...{ ...shared, className: "font-bold" }} />
        </>;
    `,
    );
    assert.deepEqual(
        findings.map(({ details }) => details),
        [["text-lg"], ["font-semibold"], ["style.fontSize"], ["font-bold"]],
    );
    assert.deepEqual(
        review.map(({ attribute }) => attribute),
        ["spread", "spread"],
    );
});

test("shared equipment screens retain the same feedback checks as their mounts", () => {
    const { findings } = scan(
        "n26/frontend/equipment/Command.tsx",
        'const Message = () => <p role="alert">Could not save.</p>',
    );
    assert.deepEqual(
        findings.map(({ rule }) => rule),
        ["feedback"],
    );
});

test("finds controls, overlays and feedback with shared replacements", () => {
    const { findings } = scan(
        path,
        `
        const Page = () => <dialog>
            <button type="button">Close</button>
            <select />
            <p aria-live="polite">Saved</p>
            <div role="menu" />
            <Alert />
        </dialog>;
    `,
    );
    assert.deepEqual(
        findings.map(({ rule }) => rule),
        ["overlay", "control", "control", "feedback", "overlay"],
    );
});

test("ratchet detects copies, stale entries and moves regardless of total", () => {
    const original = "<h2>Crew</h2>";
    const baseline = counts(scan(path, `<>${original}<button /></>`).findings);
    const same = counts(
        scan(path, `\n<>\n<h2> Crew </h2>\n<button />\n</>`).findings,
    );
    assert.deepEqual(compare(same, baseline), { added: [], stale: [] });
    const copy = counts(scan(path, `<>${original}${original}</>`).findings);
    assert.equal(compare(copy, baseline).added.length, 1);
    assert.equal(compare(copy, baseline).stale.length, 1);
    const move = counts(
        scan(path.replace("Feature", "Moved"), original).findings,
    );
    assert.equal(compare(move, baseline).added.length, 1);
    assert.equal(compare(move, baseline).stale.length, 2);
    assert.deepEqual(compare({}, baseline).added, []);
    assert.equal(compare({}, baseline).stale.length, 2);
});

test("CLI rejects baseline growth against the target commit and only prunes removals", (t) => {
    const cwd = mkdtempSync(join(tmpdir(), "n26-design-ratchet-"));
    t.after(() => rmSync(cwd, { recursive: true, force: true }));
    const baselinePath = "n26/frontend/tooling/design-baseline.json";
    mkdirSync(dirname(join(cwd, path)), { recursive: true });
    mkdirSync(dirname(join(cwd, baselinePath)), { recursive: true });
    const write = (file, content) => writeFileSync(join(cwd, file), content);
    const initial = "<><h2>Crew</h2><button /></>";
    const inheritedLayout = '<section className="space-y-2"><Card /></section>';
    const inheritedPath = path.replace("Feature", "Inherited");
    const git = (...args) =>
        execFileSync("git", args, { cwd, encoding: "utf8" });
    const script = fileURLToPath(
        new URL("./check_n26_design.mjs", import.meta.url),
    );
    const run = (mode, sha = "") =>
        spawnSync(process.execPath, [script, mode], {
            cwd,
            encoding: "utf8",
            env: { ...process.env, N26_DESIGN_BASE_SHA: sha },
        });
    write(path, initial);
    assert.equal(run("--capture").status, 0);
    assert.equal(run("--capture").status, 1);
    write(inheritedPath, inheritedLayout);
    git("init", "--quiet");
    git("add", ".");
    git(
        "-c",
        "user.name=Ratchet Test",
        "-c",
        "user.email=ratchet@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        "commit",
        "--quiet",
        "-m",
        "Initial baseline",
    );
    const sha = git("rev-parse", "HEAD").trim();
    rmSync(join(cwd, inheritedPath));
    assert.equal(run("--check", sha).status, 0);

    const replaced = "<h2>New heading</h2>";
    write(path, replaced);
    assert.equal(run("--prune").status, 1);
    write(baselinePath, JSON.stringify(counts(scan(path, replaced).findings)));
    const guarded = run("--check", sha);
    assert.equal(guarded.status, 1);
    assert.match(guarded.stderr, /Baseline grew/);

    write(baselinePath, JSON.stringify(counts(scan(path, initial).findings)));
    write(path, "<h2>Crew</h2>");
    assert.match(run("--check", sha).stderr, /stale baseline/);
    assert.equal(run("--prune", sha).status, 0);
    assert.equal(run("--check", sha).status, 0);
    const report = JSON.parse(run("--report").stdout);
    assert.equal(report.total, 1);
    assert.deepEqual(report.byWorkflowAndRule, {
        "test-workflow": { heading: 1 },
    });

    write(
        path,
        '<><h2>Crew</h2><div className="space-y-3"><Field /><Field /></div></>',
    );
    const rawLayout = run("--check", sha);
    assert.equal(rawLayout.status, 1);
    assert.match(rawLayout.stderr, /\[layout\] Stack, space-y-3/);

    write(path, "<h2>Crew</h2>");
    write(inheritedPath, inheritedLayout);
    assert.equal(run("--adopt-layout").status, 1);
    assert.equal(run("--adopt-layout", sha).status, 0);
    assert.equal(run("--check", sha).status, 0);

    const duplicated = `<>${inheritedLayout}${inheritedLayout}</>`;
    write(inheritedPath, duplicated);
    assert.match(run("--adopt-layout", sha).stderr, /Baseline grew/);
    write(inheritedPath, inheritedLayout);
    write(path, inheritedLayout);
    assert.match(run("--adopt-layout", sha).stderr, /Baseline grew/);

    const newPath = path.replace("Feature", "Added");
    write(path, "<h2>Crew</h2>");
    write(newPath, inheritedLayout);
    assert.match(run("--adopt-layout", sha).stderr, /Baseline grew/);

    const scenarioPath = "n26/frontend/scenarios/useScenario.ts";
    mkdirSync(dirname(join(cwd, scenarioPath)), { recursive: true });
    write(
        scenarioPath,
        `
        import { useState } from "react";
        export function useScenario(enabled: boolean) {
            if (enabled) useState(false);
        }
    `,
    );
    const scenarioReport = JSON.parse(run("--report").stdout);
    assert.equal(
        scenarioReport.byWorkflowAndRule["shared/scenarios"]["hook-order"],
        1,
    );
    assert.match(
        run("--adopt-coverage", sha).stderr,
        /Baseline grew: hook-order/,
    );
});
