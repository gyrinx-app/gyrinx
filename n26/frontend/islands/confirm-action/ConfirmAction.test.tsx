import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { removeForm } from "../../test/holdings";
import { CommandConfirmation } from "../../ui/Confirmation";
import { ConfirmAction, type ConfirmActionProps } from "./ConfirmAction";

const owner = { name: "player", href: "/u/player/", badge: null };

function page(overrides: Partial<ConfirmActionProps> = {}): ConfirmActionProps {
    return {
        title: "Delete The Ashen Choir?",
        lead: "Escher — 2 fighters, 110¢ rating.",
        action: "/n26/gangs/1/delete/",
        csrfToken: "csrf",
        submitLabel: "Delete gang",
        submitVariant: "danger",
        cancelUrl: "/n26/gangs/1/",
        cancelLabel: "Cancel",
        breadcrumbs: [
            { label: "player", person: owner },
            { label: "The Ashen Choir", href: "/n26/gangs/1/" },
            { label: "Delete" },
        ],
        alerts: [
            {
                tone: "warning",
                title: "You cannot undo this",
                body: "You will not be able to bring it back.",
                aside: null,
            },
        ],
        facts: [],
        checkbox: null,
        hidden: [],
        notes: [],
        sections: [],
        empty: "",
        bullets: [],
        choice: null,
        errors: [],
        ...overrides,
    };
}

function submitted(label: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: label,
    }).form!;
    return { form, data: new FormData(form) };
}

it("posts a danger confirmation and offers cancel as a link", () => {
    render(<ConfirmAction {...page()} />);
    const { form, data } = submitted("Delete gang");
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe("/n26/gangs/1/delete/");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/n26/gangs/1/");
    expect(screen.getByRole("alert").textContent).toContain(
        "You cannot undo this",
    );
    expect(screen.getAllByRole("button", { name: "Delete gang" })).toHaveLength(
        1,
    );
    expect(
        screen.getByRole("link", { name: "player" }).getAttribute("href"),
    ).toBe("/u/player/");
});

it("keeps repeated fields and an unticked rating box", () => {
    render(
        <ConfirmAction
            {...page({
                title: "Not enough trade points",
                submitLabel: "Buy Mesh armour anyway",
                submitVariant: "success",
                alerts: [
                    {
                        tone: "warning",
                        title: "Not enough trade points for this purchase",
                        body: "Mesh armour uses 3 trade points.",
                        aside: {
                            lead: "You can buy it anyway.",
                            rest: "The purchase records trade points without linking them to an action.",
                        },
                    },
                ],
                facts: [
                    {
                        label: "Remaining",
                        value: "-2",
                        sub: "",
                        ruled: true,
                        strong: true,
                    },
                ],
                checkbox: {
                    name: "rate",
                    value: "paid",
                    label: "Match rating to price",
                    description: "Leave unticked to keep the full rating.",
                    checked: false,
                },
                hidden: [
                    ["thing", "mesh"],
                    ["part", "a"],
                    ["part", "b"],
                    ["confirmed", "tp-overspend"],
                ],
            })}
        />,
    );
    const { data } = submitted("Buy Mesh armour anyway");
    expect(data.getAll("part")).toEqual(["a", "b"]);
    expect(data.get("thing")).toBe("mesh");
    expect(data.get("confirmed")).toBe("tp-overspend");
    expect(data.get("rate")).toBeNull();
    expect(screen.getByText("Remaining").nextElementSibling?.textContent).toBe(
        "-2",
    );
    fireEvent.click(screen.getByRole("checkbox", { name: /Match rating/ }));
    expect(
        new FormData(submitted("Buy Mesh armour anyway").form).get("rate"),
    ).toBe("paid");
});

it("offers no submit when the action is refused", () => {
    render(
        <ConfirmAction
            {...page({
                submitLabel: "",
                cancelLabel: "Back",
                alerts: [
                    {
                        tone: "warning",
                        title: "",
                        body: "It is used by a rule.",
                        aside: null,
                    },
                ],
            })}
        />,
    );
    expect(screen.queryByRole("button", { name: "Delete gang" })).toBeNull();
    expect(screen.getByRole("link", { name: "Back" })).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain(
        "It is used by a rule.",
    );
});

it("lists each gang and a muted empty pick", () => {
    render(
        <ConfirmAction
            {...page({
                notes: ["Unarchiving gives Faith to the gangs listed here."],
                sections: [
                    {
                        title: "Gangs that have Faith",
                        lines: [
                            { label: "Ash Wolves", value: "1", muted: false },
                            {
                                label: "Rust Kings",
                                value: "Nothing picked yet",
                                muted: true,
                            },
                        ],
                    },
                ],
                empty: "",
            })}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "Gangs that have Faith" }),
    ).toBeTruthy();
    expect(screen.getByText("Nothing picked yet").className).toContain(
        "text-muted",
    );
    expect(
        screen.getByText("Ash Wolves").nextElementSibling?.className ?? "",
    ).not.toContain("text-muted");
});

it("lists consequences and posts the selected gang choice", () => {
    render(
        <ConfirmAction
            {...page({
                title: "Remove vex from Dust Falls?",
                submitLabel: "Remove",
                alerts: [
                    {
                        tone: "warning",
                        title: "Choose what happens to their gangs",
                        body: "will stop being a player in Dust Falls. They can be invited again.",
                        aside: null,
                        person: {
                            name: "vex",
                            href: "/u/vex/",
                            badge: null,
                        },
                    },
                ],
                bullets: [
                    "The Ashen Choir stops holding this territory.",
                    "You can immediately reassign this territory.",
                ],
                choice: {
                    name: "gangs",
                    legend: "Their gangs in Dust Falls",
                    items: ["The Ashen Choir", "The Grey Hounds"],
                    options: [
                        {
                            value: "keep",
                            label: "Keep their gangs in the campaign",
                            description:
                                "Each gang keeps playing, and you can still record battles for it.",
                            checked: true,
                        },
                        {
                            value: "remove",
                            label: "Remove their gangs from the campaign",
                            description:
                                "Each gang loses its campaign data, and any assets it holds are returned to Dust Falls. Its models, gear and credits stay.",
                            checked: false,
                        },
                    ],
                },
            })}
        />,
    );
    expect(screen.getByRole("link", { name: "vex" }).getAttribute("href")).toBe(
        "/u/vex/",
    );
    expect(
        screen.getByText("The Ashen Choir stops holding this territory."),
    ).toBeTruthy();
    expect(submitted("Remove").data.get("gangs")).toBe("keep");
    fireEvent.click(screen.getByRole("radio", { name: /Remove their gangs/ }));
    expect(submitted("Remove").data.get("gangs")).toBe("remove");
});

it("shows a leaving gang, its losses, and unfinished battles", () => {
    render(
        <ConfirmAction
            {...page({
                title: "Leave Dust Falls?",
                submitLabel: "Leave campaign",
                notes: [
                    {
                        text: "Saved crews, post-battle reports, dice rolls and gang history will be kept.",
                        tone: "supporting",
                    },
                ],
                errors: [
                    "This model card changed. Reload the page before saving or removing it.",
                ],
                sections: [
                    {
                        title: "The Ashen Choir",
                        lines: [],
                        groups: [
                            {
                                title: "Removed from the gang",
                                lines: [
                                    {
                                        label: "Settlement",
                                        value: "Settlement",
                                        muted: false,
                                    },
                                ],
                            },
                            {
                                title: "Returned to Dust Falls",
                                lines: [
                                    {
                                        label: "Territory",
                                        value: "Old Ruins",
                                        muted: false,
                                    },
                                ],
                            },
                        ],
                    },
                    {
                        title: "Returned to Dust Falls",
                        note: "These will be unassigned.",
                        lines: [
                            {
                                label: "Territory",
                                value: "Old Ruins",
                                muted: false,
                            },
                        ],
                    },
                    {
                        title: "Post-battle reports in draft",
                        note: "You can still finish these after you leave.",
                        lines: [],
                        links: [
                            {
                                label: "The Ashen Choir: Ambush",
                                href: "/n26/reports/1/",
                            },
                        ],
                    },
                ],
            })}
        />,
    );
    expect(screen.getByText(/This model card changed/)).toBeTruthy();
    expect(
        screen.getByText(
            "Saved crews, post-battle reports, dice rolls and gang history will be kept.",
        ).className,
    ).toContain("text-muted");
    expect(
        screen.getByRole("heading", { name: "Removed from the gang" }),
    ).toBeTruthy();
    expect(screen.getByText("These will be unassigned.").className).toContain(
        "text-muted",
    );
    expect(
        screen
            .getByRole("link", { name: "The Ashen Choir: Ambush" })
            .getAttribute("href"),
    ).toBe("/n26/reports/1/");
});

it("ignores a second submit while the first is still leaving the page", () => {
    render(<ConfirmAction {...page()} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Delete gang",
    }).form!;
    const first = new Event("submit", { bubbles: true, cancelable: true });
    const second = new Event("submit", { bubbles: true, cancelable: true });
    form.dispatchEvent(first);
    form.dispatchEvent(second);
    expect(first.defaultPrevented).toBe(false);
    expect(second.defaultPrevented).toBe(true);
});

it("keeps the removal decision when the server rejects it", async () => {
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { errors: { gangs: ["Check the gangs."] } },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(
            <ConfirmAction
                {...page({
                    title: "Remove vex?",
                    action: "/players/9/remove/",
                    submitLabel: "Remove",
                    command: {
                        requestKey: "first",
                        viewer: "3",
                        revision: "original",
                    },
                    choice: {
                        name: "gangs",
                        legend: "Their gangs",
                        items: ["Iron Hounds"],
                        options: [
                            {
                                label: "Keep",
                                description: "",
                                value: "keep",
                                checked: true,
                            },
                            {
                                label: "Remove gangs",
                                description: "",
                                value: "remove",
                                checked: false,
                            },
                        ],
                    },
                })}
            />,
        );
        fireEvent.click(screen.getByLabelText("Remove gangs"));
        fireEvent.click(screen.getByRole("button", { name: "Remove" }));
        expect(await screen.findByText("Check the gangs.")).toBeTruthy();
        expect(
            screen.getByText("Please fix 1 issue in the form."),
        ).toBeTruthy();
        expect(screen.getByLabelText("Remove gangs")).toHaveProperty(
            "checked",
            true,
        );
        expect(
            Object.fromEntries(fetchMock.mock.calls[0]![1].body),
        ).toMatchObject({
            gangs: "remove",
            request_key: "first",
            revision: "original",
        });
        fireEvent.click(screen.getByLabelText("Keep"));
        expect(screen.queryByText("Check the gangs.")).toBeNull();
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

it("leaves the campaign after reviewing the departing gangs", async () => {
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json({ requestKey: "leaving", nextUrl: "/campaign/" }),
        );
    vi.stubGlobal("fetch", fetchMock);
    const navigate = vi.fn();
    const command = { viewer: "1", requestKey: "leaving", revision: "preview" };
    try {
        render(
            <CommandConfirmation
                command={command}
                onNavigate={navigate}
                page={page({
                    command,
                    action: "/campaign/leave/",
                    title: "Leave Ash Gates?",
                    submitLabel: "Leave campaign",
                    bullets: ["Slag Kings"],
                })}
            />,
        );
        expect(screen.getByText("Slag Kings")).toBeTruthy();
        fireEvent.click(screen.getByRole("button", { name: "Leave campaign" }));
        await waitFor(() =>
            expect(navigate).toHaveBeenCalledWith("/campaign/"),
        );
        expect(
            Object.fromEntries(fetchMock.mock.calls[0]![1].body),
        ).toMatchObject({ request_key: "leaving", revision: "preview" });
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

it("requests a new preview if gang removal would now cost more", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValueOnce(
                Response.json(
                    { errors: { __all__: ["Holdings changed."] } },
                    { status: 409 },
                ),
            ),
    );
    const navigate = vi.fn();
    const command = {
        viewer: "1",
        requestKey: "removing",
        revision: "preview",
    };
    const action = "/campaign/one/remove/";
    try {
        render(
            <CommandConfirmation
                command={command}
                onNavigate={navigate}
                page={page({
                    command,
                    action,
                    title: "Remove Slag Kings?",
                    submitLabel: "Remove gang",
                })}
            />,
        );
        fireEvent.click(screen.getByRole("button", { name: "Remove gang" }));
        expect(await screen.findByText("Holdings changed.")).toBeTruthy();
        fireEvent.click(screen.getByRole("button", { name: "Review changes" }));
        expect(navigate).toHaveBeenCalledWith(action);
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

it("returns to settings after archiving or restoring a definition", async () => {
    const back = "/n26/campaigns/dust/edit/?tab=counters-and-labels";
    try {
        for (const verb of ["Archive", "Unarchive"]) {
            for (const kind of ["counter", "label"]) {
                const command = {
                    viewer: "arb",
                    requestKey: verb + kind,
                    revision: "preview",
                };
                const fetchMock = vi.fn().mockResolvedValueOnce(
                    Response.json({
                        requestKey: command.requestKey,
                        nextUrl: back,
                    }),
                );
                vi.stubGlobal("fetch", fetchMock);
                const navigate = vi.fn();
                const submitLabel = verb + " " + kind;
                const { unmount } = render(
                    <CommandConfirmation
                        command={command}
                        onNavigate={navigate}
                        page={page({
                            command,
                            action: "/settings/" + verb + "/" + kind + "/",
                            title: submitLabel + "?",
                            submitLabel,
                            cancelUrl: back,
                            alerts: [],
                        })}
                    />,
                );
                fireEvent.click(
                    screen.getByRole("button", { name: submitLabel }),
                );
                await waitFor(() =>
                    expect(navigate).toHaveBeenCalledWith(back),
                );
                expect(
                    Object.fromEntries(fetchMock.mock.calls[0][1].body),
                ).toMatchObject({
                    request_key: command.requestKey,
                    revision: "preview",
                });
                unmount();
            }
        }
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

it("confirms the original holding after a lost reply", async () => {
    const onNavigate = vi.fn();
    const form = removeForm();
    const nextUrl = "/campaign/?asset_sort=name#assets";
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("Offline"))
        .mockResolvedValueOnce(
            Response.json({ requestKey: "remove", nextUrl }),
        );
    vi.stubGlobal("fetch", fetcher);
    try {
        const first = render(
            <CommandConfirmation
                page={form}
                command={form.command}
                onNavigate={onNavigate}
            />,
        );
        fireEvent.submit(submitted("Remove").form);
        await screen.findByRole("button", { name: "Retry save" });
        first.unmount();
        render(
            <CommandConfirmation
                page={{ ...form, csrfToken: "fresh" }}
                command={{
                    ...form.command,
                    requestKey: "other",
                    revision: "new",
                }}
                onNavigate={onNavigate}
            />,
        );
        fireEvent.submit(submitted("Retry save").form);
        await waitFor(() => expect(onNavigate).toHaveBeenCalledWith(nextUrl));
        expect(fetcher.mock.calls[1][1].body.get("request_key")).toBe("remove");
        expect(fetcher.mock.calls[1][1].body.get("revision")).toBe("checked");
        expect(fetcher.mock.calls[1][1].body.get("csrfmiddlewaretoken")).toBe(
            "fresh",
        );
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

it("confirms an archive and navigates to campaigns once", async () => {
    const command = {
        viewer: "arb",
        requestKey: "archive",
        revision: "two gangs",
    };
    const onNavigate = vi.fn();
    const fetcher = vi.fn().mockResolvedValueOnce(
        Response.json({
            requestKey: "archive",
            nextUrl: "/n26/campaigns/",
        }),
    );
    vi.stubGlobal("fetch", fetcher);
    try {
        render(
            <CommandConfirmation
                command={command}
                onNavigate={onNavigate}
                page={page({
                    command,
                    action: "/n26/campaigns/dust/archive/",
                    title: "Archive Dust Falls?",
                    submitLabel: "Archive campaign",
                    lead: "Two gangs will leave the campaign.",
                })}
            />,
        );
        const submit = screen.getByRole("button", { name: "Archive campaign" });
        expect(
            screen.getByText("Two gangs will leave the campaign."),
        ).toBeTruthy();
        fireEvent.click(submit);
        fireEvent.click(submit);
        await waitFor(() =>
            expect(onNavigate).toHaveBeenCalledWith("/n26/campaigns/"),
        );
        expect(fetcher).toHaveBeenCalledTimes(1);
        expect(Object.fromEntries(fetcher.mock.calls[0][1].body)).toMatchObject(
            { request_key: "archive", revision: "two gangs" },
        );
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});
