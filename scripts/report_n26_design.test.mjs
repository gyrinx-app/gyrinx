import { test } from "node:test";
import assert from "node:assert/strict";
import { area, additions, parseChanges, report } from "./report_n26_design.mjs";

const app = "n26/frontend/islands/edit/Edit.tsx";
const ui = "n26/frontend/ui/index.tsx";
const demo = "n26/frontend/islands/gallery-examples/page-header/01-edit.tsx";

test("gallery examples and Cotton changes stay with the design system", () => {
    const paths = [
        ui,
        demo,
        "n26/core/templates/cotton/n26/card/index.html",
        "n26/designsystem/assets/app.css",
        "n26/frontend/tooling/export_cotton_recipes.py",
    ];
    for (const path of paths) assert.equal(area(path), "Design system");
    assert.match(
        report(
            paths.map((path) => ({ path })),
            assert.fail,
        ),
        /React · Design system/,
    );
    assert.equal(area("n26/frontend/choices/Picker.tsx"), "Application");
    assert.equal(area("n23/core/views.py"), null);
});

test("flag changed expressions and duplicate uses, ignoring line moves", () => {
    const before = '<Text className="mt-1" style={old}/>';
    const after =
        '<>\n<Text className="mt-1" style={next}/>\n<Text className="mt-1" iconClassName={size} {...rest}/></>';
    assert.deepEqual(
        additions(app, before, after).map(({ name, line }) => [name, line]),
        [
            ["style", 2],
            ["className", 3],
            ["iconClassName", 3],
            ["spread", 3],
        ],
    );
});

test("show production styling and spreads separately without printing source", () => {
    const text = report(
        [
            { path: app },
            { path: ui },
            { path: app.replace(".tsx", ".test.tsx") },
        ],
        () => "<div {...rest} className={secret}/>",
    );
    assert.match(text, /Mixed application and design system/);
    assert.match(text, /attributes: \*\*1\*\*.*review: \*\*1/);
    assert.match(text, /className L1/);
    assert.doesNotMatch(text, /secret/);
});

test("a rename across the boundary shows both owners and newly exposed styling", () => {
    const changes = parseChanges(
        ["R100", ui, app, "D", "old.tsx", ""].join("\0"),
    );
    const text = report(changes, (side) => {
        assert.equal(side, "head");
        return '<div className="mt-2"/>';
    });
    assert.match(text, /Mixed/);
    assert.match(text, /className L1/);
    assert.ok(text.includes(ui));
});

test("an app rename preserves its comparison and deletes need no reads", () => {
    const next = "n26/frontend/choices/New file.tsx";
    const changes = parseChanges(
        ["R095", app, next, "D", "n26/frontend/choices/Old.tsx", ""].join("\0"),
    );
    const text = report(changes, (side, path) => {
        assert.equal(path, side === "base" ? app : next);
        return '<div className="mt-2"/>';
    });
    assert.match(text, /React · Application/);
    assert.match(text, /attributes: \*\*0/);
});

test("parse each side of an extension-changing rename with its own grammar", () => {
    const ts = app.replace(".tsx", ".ts");
    const read = (_, path) =>
        path === ts
            ? "const value = <number>input;"
            : '<div className="mt-2"/>';
    assert.match(
        report([{ oldPath: app, path: ts }], read),
        /attributes: \*\*0/,
    );
    assert.match(report([{ oldPath: ts, path: app }], read), /className L1/);
});
