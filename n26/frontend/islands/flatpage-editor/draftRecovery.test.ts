import { afterEach, expect, it } from "vitest";
import {
    recover,
    recoveryText,
    retain,
    type Interrupted,
} from "./draftRecovery";

const key = "draft:test";
const pending: Interrupted = {
    request: {
        version: "live",
        draftVersion: 5,
        title: "Map",
        proposal: { path: "/map/", audience: "groups", groups: [4, 7] },
        blocks: [
            {
                type: "p",
                children: [{ text: "First " }, { text: "game", bold: true }],
            },
            {
                type: "faq",
                label: "Where?",
                children: [{ text: "Outside the gate" }],
            },
            {
                type: "carousel",
                items: [["And then?", "Trade."]],
                children: [{ text: "" }],
            },
        ],
    },
};

afterEach(() => sessionStorage.clear());

it("keeps the original proposal when there is later text to recover", () => {
    const groups = [{ id: 7, name: "Staff", member: true }];
    const text = recoveryText(pending, groups);
    for (const phrase of [
        "Map",
        "/map/",
        "First game",
        "Where?",
        "Outside the gate",
        "And then?",
        "Trade.",
        "Staff",
    ]) {
        expect(text).toContain(phrase);
    }
    const work = {
        ...pending,
        later: {
            title: "A new title",
            blocks: [{ type: "p", children: [{ text: "Next page" }] }],
        },
    };
    expect(retain(key, work)).toBe(true);
    expect(recover(key)).toEqual(work);
    expect(recover("another-user")).toBeUndefined();
    expect(recoveryText(work)).toContain("A new title");
    expect(recoveryText(work)).toContain("/map/");
});

it("ignores malformed or expired data without loading it into the editor", () => {
    sessionStorage.setItem(key, "{");
    expect(recover(key)).toBeUndefined();
    expect(sessionStorage.getItem(key)).toBeNull();
    for (const record of [
        { time: Date.now() - 86400001, ...pending },
        { time: Date.now(), ...pending, later: false },
        { time: Date.now(), request: { ...pending.request, blocks: {} } },
        {
            time: Date.now(),
            request: { ...pending.request, proposal: { path: 0 } },
        },
        {
            time: Date.now(),
            request: {
                ...pending.request,
                proposal: { ...pending.request.proposal, groups: ["1"] },
            },
        },
        { time: Date.now(), request: { ...pending.request, draftVersion: -1 } },
    ]) {
        sessionStorage.setItem(key, JSON.stringify(record));
        expect(recover(key)).toBeUndefined();
        expect(sessionStorage.getItem(key)).toBeNull();
    }
});

it("parses just the save fields from the recovery copy", () => {
    sessionStorage.setItem(
        key,
        JSON.stringify({
            time: Date.now(),
            request: {
                ...pending.request,
                extra: "ignore",
                proposal: { ...pending.request.proposal, extra: "ignore" },
            },
            source: "back",
            key: "other",
        }),
    );
    expect(recover(key)?.request).toEqual(pending.request);
});
