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

it("preserves a cover edit and a later removal, including rich answers in the recovery text", () => {
    const cover = { src: "/media/guide.jpg", alt: "The outpost" };
    const request = { ...pending.request, cover };
    retain(key, { request });
    const saved = recover(key)!;
    expect(saved.request.cover).toEqual(cover);
    expect(recoveryText(saved)).toContain(cover.src);
    expect(recoveryText(saved)).toContain(cover.alt);
    const body = [
        {
            type: "p",
            children: [{ text: "Bring " }, { text: "water", bold: true }],
        },
    ];
    const later = {
        title: "Draft",
        cover: null,
        blocks: [
            { type: "example", detail: body, children: [{ text: "Guide" }] },
            {
                type: "carousel",
                items: [
                    ["Where?", [{ type: "p", children: [{ text: "Here" }] }]],
                ],
            },
        ],
    };
    retain(key, { request, later });
    expect(recover(key)).toEqual({ request, later });
    const text = recoveryText(recover(key)!);
    expect(text).toContain("Bring water");
    expect(text).toContain("Where?\nHere");
    expect(text).not.toContain(cover.src);
    retain(key, {
        request: {
            ...request,
            cover: { ...cover, alt: 123 } as unknown as typeof cover,
        },
    });
    expect(recover(key)).toBeUndefined();
});

it("separates paragraphs in a formatted card when recovering unsaved work", () => {
    const blocks = [
        {
            type: "note",
            label: "Tip",
            children: [
                {
                    type: "p",
                    children: [
                        { text: "First " },
                        { text: "thing", bold: true },
                    ],
                },
                { type: "p", children: [{ text: "Second thing" }] },
            ],
        },
    ];
    expect(recoveryText({ request: { ...pending.request, blocks } })).toContain(
        "Tip\nFirst thing\nSecond thing",
    );
});
it("retains changelog metadata for retries and offers readable text after conflicts", () => {
    const details = {
        date: "2026-02-12",
        tags: ["tag-1"],
        flairs: [
            { text: "New", colour: "red", active: true, pulse: false },
            { text: "", colour: "default", active: false, pulse: false },
        ],
    };
    const request = { ...pending.request, proposal: undefined, details };
    const work = {
        request,
        later: {
            title: "Second",
            blocks: [],
            details: { ...details, date: "2026-02-13" },
        },
    };
    retain(key, work);
    expect(recover(key)).toEqual(work);
    const text = recoveryText(work, [], [{ id: "tag-1", name: "N26" }]);
    expect(text).toContain("2026-02-13");
    expect(text).toContain("N26");
    expect(text).toContain("New");
    retain(key, {
        request: { ...request, details: { ...details, flairs: [] } },
    });
    expect(recover(key)).toBeUndefined();
});
