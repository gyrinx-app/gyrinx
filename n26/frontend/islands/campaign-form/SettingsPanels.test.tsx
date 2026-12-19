import {
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { expect, it, vi, afterEach, test } from "vitest";
import userEvent from "@testing-library/user-event";
import { captureSuccessToasts } from "../../test/toasts";
import { mountHoldingDialogs } from "../../test/holdings";
import {
    assetType as props,
    counter,
    label,
} from "../../test/campaignSettings";
import type { Settings } from "./CampaignSettings";
import { CampaignPage } from "./CampaignPage";

const root = {
    campaign: { name: "Dust Falls", href: "/campaign/" },
    listHref: "/campaigns/",
    owner: { name: "arbitrator" },
    switcher: {
        heading: "Your campaigns",
        menuLabel: "Switch campaign",
        placeholder: "Search campaigns",
        items: [],
    },
    viewer: "arb",
    tabs: [
        {
            id: "general" as const,
            href: "/n26/campaigns/dust/edit/",
            label: "General",
        },
        {
            id: "counters-and-labels" as const,
            href: counter.cancelUrl,
            label: "Counters and labels",
        },
        { id: "asset-types" as const, href: props.back, label: "Asset types" },
    ],
};

afterEach(() => {
    history.replaceState(null, "", "/");
    sessionStorage.clear();
    vi.unstubAllGlobals();
});

function submitted(name: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", { name }).form!;
    return { form, data: new FormData(form) };
}

const settings: Settings = {
    kind: "settings",
    action: counter.cancelUrl,
    viewer: "arb",
    counter,
    label,
    shared: "Reputation comes with Dust Falls.",
    counters: [{ id: "r", name: "Reputation", opening: 0 }],
    labels: [],
    archived: [],
};
const alignment = {
    id: "a",
    name: "Alignment",
    archive_href: "/archive/a/",
    options: ["Law Abiding", "Outlaw"],
};
const active = { ...settings, labels: [alignment] };
const archived: Settings = {
    ...settings,
    archived: [
        { id: "a", kind: "label", href: "/restore/a/", name: "Alignment" },
    ],
};

function renderSettings(page: Settings = active) {
    history.replaceState(null, "", page.action);
    mountHoldingDialogs();
    return render(
        <CampaignPage {...root} tab="counters-and-labels" panel={page} />,
    );
}

function preview(restore = false) {
    return Response.json({
        command: {
            viewer: "arb",
            requestKey: restore ? "restored" : "archived",
            revision: "earlier",
        },
        title: restore ? "Unarchive Alignment?" : "Archive Alignment?",
        submitLabel: restore ? "Unarchive label" : "Archive label",
        submitVariant: restore ? "success" : "danger",
        cancelLabel: "Cancel",
        action: restore ? "/restore/a/" : alignment.archive_href,
        cancelUrl: settings.action,
        csrfToken: "csrf",
        facts: [],
        hidden: [],
        notes: [],
        alerts: [],
        bullets: [],
        errors: [],
        sections: [
            {
                title: "Affected gangs",
                lines: [{ label: "Ash Wolves", value: "Outlaw", muted: false }],
            },
        ],
    });
}
function updated(key: string, page: Settings) {
    return Response.json({ requestKey: key, settings: page, notice: "Saved." });
}

it("adds a label and a counter without leaving settings", async () => {
    const request = vi
        .fn()
        .mockResolvedValueOnce(updated("label-key", active))
        .mockResolvedValueOnce(
            updated("key", {
                ...active,
                counters: [{ name: "Meat", id: "m", opening: 4 }],
            }),
        );
    vi.stubGlobal("fetch", request);
    renderSettings(settings);
    expect(
        screen.queryByRole("link", { name: "Archive Reputation" }),
    ).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "Add label" }));
    expect(location.search).toContain("add=label");
    fireEvent.submit(submitted("Add label").form);
    expect(await screen.findByText("Law Abiding · Outlaw")).toBeTruthy();
    expect(location.pathname + location.search).toBe(settings.action);
    fireEvent.click(screen.getByRole("link", { name: "Add counter" }));
    fireEvent.change(screen.getByLabelText("Name *"), {
        target: { value: "Meat" },
    });
    fireEvent.change(screen.getByLabelText("Starting value *"), {
        target: { value: "4" },
    });
    fireEvent.submit(submitted("Add counter").form);
    expect(await screen.findByText("Starting value 4")).toBeTruthy();
    expect(request.mock.calls[0][0]).toBe(label.action + "?settings=1");
    expect(Object.fromEntries(request.mock.calls[0][1].body)).toMatchObject({
        name: "Alignment",
        options: "Law Abiding\nOutlaw",
        request_key: "label-key",
    });
    expect(Object.fromEntries(request.mock.calls[1][1].body)).toMatchObject({
        name: "Meat",
        opening: "4",
        request_key: "key",
    });
    expect(screen.queryByRole("dialog")).toBeNull();
});

it("previews archive and restore and updates the affected lists", async () => {
    const toasts = captureSuccessToasts();
    const request = vi
        .fn()
        .mockResolvedValueOnce(preview())
        .mockResolvedValueOnce(updated("archived", archived))
        .mockResolvedValueOnce(preview(true))
        .mockResolvedValueOnce(updated("restored", active));
    vi.stubGlobal("fetch", request);
    renderSettings();
    fireEvent.click(screen.getByRole("link", { name: "Archive Alignment" }));
    expect(await screen.findByText("Ash Wolves")).toBeTruthy();
    expect(screen.getByText("Outlaw")).toBeTruthy();
    fireEvent.click(
        await screen.findByRole("button", { name: "Archive label" }),
    );
    const restore = await screen.findByRole("link", {
        name: "Unarchive Alignment",
    });
    await waitFor(() => expect(document.activeElement).toBe(restore));
    expect(toasts).toEqual(["Saved."]);
    fireEvent.click(restore);
    expect(await screen.findByText("Ash Wolves")).toBeTruthy();
    fireEvent.click(
        await screen.findByRole("button", { name: "Unarchive label" }),
    );
    expect(await screen.findByText("Law Abiding · Outlaw")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Archived" })).toBeNull();
    await waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("link", { name: "Archive Alignment" }),
        ),
    );
    expect(toasts).toEqual(["Saved.", "Saved."]);
    expect(request.mock.calls[1][0]).toBe("/archive/a/?settings=1");
    expect(request.mock.calls[3][0]).toBe("/restore/a/?settings=1");
    expect(Object.fromEntries(request.mock.calls[1][1].body)).toMatchObject({
        request_key: "archived",
        revision: "earlier",
    });
});

it("keeps both label errors until each field is corrected and retries exactly", async () => {
    const toasts = captureSuccessToasts();
    const request = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { errors: { name: ["Name taken."], options: ["Duplicate."] } },
                { status: 422 },
            ),
        )
        .mockRejectedValueOnce(new Error("Lost response"))
        .mockResolvedValueOnce(updated("label-key", active));
    vi.stubGlobal("fetch", request);
    renderSettings(settings);
    fireEvent.click(screen.getByRole("link", { name: "Add label" }));
    fireEvent.submit(submitted("Add label").form);
    expect(
        await screen.findByText("Please fix 2 issues in the form."),
    ).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Name *"), {
        target: { value: "Side" },
    });
    expect(screen.queryByText("Name taken.")).toBeNull();
    expect(screen.getByText("Duplicate.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Options *"), {
        target: { value: "Rebel\nGuild" },
    });
    fireEvent.submit(submitted("Add label").form);
    fireEvent.click(await screen.findByRole("button", { name: "Retry save" }));
    await waitFor(() => expect(toasts).toEqual(["Saved."]));
    expect(String(request.mock.calls[1][1].body)).toBe(
        String(request.mock.calls[2][1].body),
    );
});

it("reviews changed settings after another arbitrator tab archived the label", async () => {
    const request = vi
        .fn()
        .mockResolvedValueOnce(preview())
        .mockResolvedValueOnce(
            Response.json(
                { errors: { __all__: ["Gang values changed."] } },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(Response.json(archived));
    vi.stubGlobal("fetch", request);
    renderSettings();
    fireEvent.click(screen.getByRole("link", { name: "Archive Alignment" }));
    fireEvent.click(
        await screen.findByRole("button", { name: "Archive label" }),
    );
    fireEvent.click(
        await screen.findByRole("button", { name: "Review changes" }),
    );
    expect(
        await screen.findByRole("link", { name: "Unarchive Alignment" }),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(location.pathname + location.search).toBe(settings.action);
});

test("creates and renames an asset type without leaving settings", async () => {
    mountHoldingDialogs();
    const user = userEvent.setup();
    const addHref = "/types/add/";
    const item = {
        label: "Rakit",
        plural: "Rakits",
        group: "",
        href: props.action,
        ownership: "Transferable",
    };
    const settings = {
        types: [item],
        shared: "Territories come with this campaign.",
        addHref,
    };
    const toasts = captureSuccessToasts();
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json({
                ...props,
                heading: "Add an asset type",
                action: addHref,
                commandHref: addHref,
                values: {
                    label_singular: "",
                    label_plural: "",
                    display_group: "",
                    ownership: "pooled",
                    request_key: "new",
                },
            }),
        )
        .mockResolvedValueOnce(
            Response.json({ settings, message: "Added Rakit." }),
        )
        .mockResolvedValueOnce(Response.json(props))
        .mockResolvedValueOnce(
            Response.json(
                { errors: { label_singular: ["This label is taken."] } },
                { status: 422 },
            ),
        )
        .mockResolvedValueOnce(
            Response.json({
                settings: {
                    ...settings,
                    types: [
                        {
                            ...item,
                            label: "Route",
                            plural: "Routes",
                            group: "Trade",
                        },
                    ],
                },
                message: "Saved Route.",
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    history.replaceState(null, "", props.back);
    render(
        <CampaignPage
            {...root}
            tab="asset-types"
            panel={{ ...settings, types: [] }}
        />,
    );
    expect(screen.getByText(/no asset types of its own/)).toBeTruthy();
    await user.click(screen.getByRole("link", { name: "Add asset type" }));
    const add = within(await screen.findByRole("dialog"));
    await user.type(add.getByRole("textbox", { name: "Label *" }), "Rakit");
    await user.click(add.getByRole("button", { name: "Add asset type" }));
    expect(fetcher.mock.calls[1][1].body.get("request_key")).toBe("new");
    await user.click(await screen.findByRole("link", { name: "Edit Rakit" }));
    const editor = within(await screen.findByRole("dialog"));
    const label = editor.getByRole("textbox", { name: "Label *" });
    await user.clear(label);
    await user.type(label, "Territory");
    await user.type(
        editor.getByRole("textbox", { name: "Display group" }),
        "Trade",
    );
    await user.click(editor.getByRole("button", { name: "Save asset type" }));
    expect(await editor.findByText("This label is taken.")).toBeTruthy();
    expect(label.getAttribute("aria-invalid")).toBe("true");
    expect(editor.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(
        editor.getByRole("textbox", { name: "Display group" }),
    ).toHaveProperty("value", "Trade");
    await user.clear(label);
    await user.type(label, "Route");
    await user.clear(editor.getByRole("textbox", { name: "Plural label" }));
    await user.click(editor.getByRole("button", { name: "Save asset type" }));
    expect(
        await screen.findByText("Routes · Transferable · Trade"),
    ).toBeTruthy();
    expect(document.activeElement).toBe(
        screen.getByRole("link", { name: "Edit Route" }),
    );
    expect(toasts).toEqual(["Added Rakit.", "Saved Route."]);
});
