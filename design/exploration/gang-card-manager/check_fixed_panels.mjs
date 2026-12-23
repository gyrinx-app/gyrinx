import assert from "node:assert/strict";
import * as M from "./src/card-manager-model.js";
const initial = M.defaults();
const panelOrder = (nodes) =>
    M.find(nodes, "special").children.map((n) => n.id);
assert(M.isPanelSection(initial.at(-1)));
assert.equal(initial.at(-1).pin, null);
assert.deepEqual(M.selectedIds(initial, ["special"]), []);
assert.deepEqual(M.move(initial, ["special"], -1), initial);
for (const pin of ["top", "bottom", null])
    assert.deepEqual(M.setPin(initial, ["campaign", "special"], pin), initial);
assert.deepEqual(M.ungroup(initial, ["special"]), initial);
assert.deepEqual(M.groupSelection(initial, ["nyx", "stash"]), initial);
assert.deepEqual(M.groupByType(initial, ["stash"]), initial);
assert(!M.canRelocate(initial, ["stash"], "nyx"));
assert(!M.canRelocate(initial, ["nyx"], "stash"));
assert(!M.canRelocate(initial, ["nyx"], "special"));
assert(!M.canRelocate(initial, ["special"], "nyx"));
const moved = M.relocate(initial, ["stash"], "campaign", "before");
assert.deepEqual(panelOrder(moved), ["stash", "campaign", "actions"]);
assert(M.isPanelSection(moved.at(-1)));
assert.deepEqual(M.relocate(initial, ["stash"], "campaign", "merge"), initial);
assert.deepEqual(panelOrder(M.move(initial, ["stash"], -1)), [
    "campaign",
    "stash",
    "actions",
]);
for (const mode of [
    "name-asc",
    "name-desc",
    "rating-asc",
    "rating-desc",
    "profile",
    "default",
]) {
    const sorted = M.sortCards(moved, mode);
    assert.deepEqual(
        panelOrder(sorted),
        panelOrder(moved),
        "Sorting models must not undo panel ordering.",
    );
    assert(M.isPanelSection(sorted.at(-1)));
}
const grouped = M.groupSelection(initial, ["nyx", "ash"]);
assert.equal(grouped.find((n) => n.name === "Card group").showBox, true);
for (const source of grouped.flatMap((n) => [
    n.id,
    ...(n.children || []).map((c) => c.id),
]))
    for (const target of grouped.flatMap((n) => [
        n.id,
        ...(n.children || []).map((c) => c.id),
    ]))
        for (const mode of ["before", "after", "merge"]) {
            const next = M.relocate(grouped, [source], target, mode);
            assert.deepEqual(
                M.flatten(next)
                    .map((n) => n.id)
                    .sort(),
                M.flatten(grouped)
                    .map((n) => n.id)
                    .sort(),
            );
            assert(M.isPanelSection(next.at(-1)));
            assert(
                next
                    .slice(0, -1)
                    .every((n) =>
                        (n.children || [n]).every((c) => !M.isPanel(c.id)),
                    ),
            );
        }
const legacy = [
    {
        id: "special",
        name: "Gang panels",
        colour: "ink",
        pin: "top",
        hidden: true,
        showBox: true,
        children: [
            { id: "stash", pin: "top" },
            { id: "nyx", pin: null },
            { id: "campaign", pin: null },
        ],
    },
    { id: "ash", pin: null },
    { id: "actions", pin: "bottom" },
];
const migrated = M.clean(legacy);
assert.deepEqual(panelOrder(migrated), ["stash", "campaign", "actions"]);
assert.equal(M.find(migrated, "stash").hidden, true);
assert.equal(M.find(migrated, "nyx").id, "nyx");
assert.equal(M.find(migrated, "special").showBox, undefined);
assert.deepEqual(M.clean(migrated), migrated);
console.log(
    "Fixed panels passed: stationary section, internal arrow/drag movement, isolated groups and pins, stable sorting and legacy-layout migration.",
);
