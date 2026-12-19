import { captureSuccessToasts } from "../../test/toasts";
import { CampaignSettings, type Settings } from "./CampaignSettings";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi, afterEach } from "vitest";
import {
    AdditionWorkflow as CampaignAddition,
    type CampaignAdditionProps,
} from "./CampaignAddition";

const counter: CampaignAdditionProps = {
    kind: "counter",
    requestKey: "key",
    recoveryKey: "create-counter",
    title: "Add a counter",
    lead: "A value every gang in the campaign tracks, such as Reputation.",
    action: "/n26/campaigns/dust/counters/add/",
    csrfToken: "csrf",
    submitLabel: "Add counter",
    cancelUrl: "/n26/campaigns/dust/edit/?tab=counters-and-labels",
    sectionTitle: "The counter",
    errors: [],
    breadcrumbs: [
        {
            label: "",
            person: { name: "arbitrator", href: "/n26/users/@arbitrator/" },
        },
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        {
            label: "Counters and labels",
            href: "/n26/campaigns/dust/edit/?tab=counters-and-labels",
        },
        { label: "Add a counter" },
    ],
    name: {
        label: "Name",
        description: 'e.g. "Reputation".',
        errors: [],
        value: "",
        maxLength: 200,
    },
    opening: {
        label: "Starting value",
        description: "",
        errors: [],
        value: "0",
        min: 0,
    },
};

const label: CampaignAdditionProps = {
    kind: "label",
    requestKey: "label-key",
    recoveryKey: "create-label",
    title: "Add a label",
    lead: "An optional set of categories gangs can be placed into, such as factions.",
    action: "/n26/campaigns/dust/labels/add/",
    csrfToken: "csrf",
    submitLabel: "Add label",
    cancelUrl: counter.cancelUrl,
    sectionTitle: "The label",
    errors: [],
    breadcrumbs: [
        counter.breadcrumbs[0],
        counter.breadcrumbs[1],
        counter.breadcrumbs[2],
        counter.breadcrumbs[3],
        { label: "Add a label" },
    ],
    name: {
        label: "Name",
        description: 'What the choice is called, e.g. "Faction".',
        errors: [],
        value: "Alignment",
        maxLength: 200,
    },
    options: {
        label: "Options",
        description: 'One option per line, e.g. "Law Abiding" then "Outlaw".',
        errors: [],
        value: "Law Abiding\nOutlaw",
    },
};

function submitted(name: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", { name }).form!;
    return { form, data: new FormData(form) };
}

it("keeps the counter fields in a section card", () => {
    render(<CampaignAddition {...counter} />);
    const card = screen
        .getByRole("heading", { name: "The counter", level: 2 })
        .closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    expect(
        card?.contains(
            screen.getByRole("heading", { name: "Add a counter", level: 1 }),
        ),
    ).toBe(false);
    expect(
        card?.contains(screen.getByRole("button", { name: "Add counter" })),
    ).toBe(false);
    expect(card?.contains(screen.getByRole("link", { name: "Cancel" }))).toBe(
        false,
    );
});

it("keeps the label fields in a section card", () => {
    render(<CampaignAddition {...label} />);
    const card = screen
        .getByRole("heading", { name: "The label", level: 2 })
        .closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    expect(
        card?.contains(
            screen.getByRole("heading", { name: "Add a label", level: 1 }),
        ),
    ).toBe(false);
    expect(
        card?.contains(screen.getByRole("button", { name: "Add label" })),
    ).toBe(false);
});

it("posts a counter name and its starting value", () => {
    render(<CampaignAddition {...counter} />);
    const { form, data } = submitted("Add counter");
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(counter.action);
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(data.get("name")).toBe("");
    expect(data.get("opening")).toBe("0");
    expect(data.has("options")).toBe(false);
    const opening = screen.getByRole<HTMLInputElement>("spinbutton", {
        name: "Starting value *",
    });
    expect(opening.min).toBe("0");
    expect(opening.id).toBe("counter-opening");
    expect(
        screen.getByRole<HTMLInputElement>("textbox", { name: "Name *" })
            .maxLength,
    ).toBe(200);
    expect(screen.getByText('e.g. "Reputation".')).toBeTruthy();
    expect(screen.queryByText("Starting value *")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(counter.cancelUrl);
    expect(
        screen.getByRole("link", { name: "arbitrator" }).getAttribute("href"),
    ).toBe("/n26/users/@arbitrator/");
    expect(
        screen
            .getByRole("link", { name: "Counters and labels" })
            .getAttribute("href"),
    ).toBe(counter.cancelUrl);
});

it("posts a label name and one option per line", () => {
    render(<CampaignAddition {...label} />);
    const { data } = submitted("Add label");
    expect(data.get("name")).toBe("Alignment");
    expect(data.get("options")).toBe("Law Abiding\nOutlaw");
    expect(data.has("opening")).toBe(false);
    const options = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Options *",
    });
    expect(options.name).toBe("options");
    expect(options.rows).toBe(4);
    expect(options.id).toBe("label-options");
    expect(
        screen.getByText(
            'One option per line, e.g. "Law Abiding" then "Outlaw".',
        ),
    ).toBeTruthy();
});

it("shows a refusal and the field the reader can correct", () => {
    render(
        <CampaignAddition
            {...counter}
            errors={["Dust Falls already has a counter called Meat."]}
            name={{
                ...counter.name,
                value: "Meat",
                errors: ["This field is required."],
            }}
            opening={{
                ...counter.opening,
                value: "",
                errors: ["Enter a whole number."],
            }}
        />,
    );
    expect(
        screen.getByText("Dust Falls already has a counter called Meat."),
    ).toBeTruthy();
    expect(screen.getByText("This field is required.")).toBeTruthy();
    expect(screen.getByText("Enter a whole number.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("spinbutton", {
            name: "Starting value *",
        }).value,
    ).toBe("");
});

it("shows a repeated option on the options field", () => {
    render(
        <CampaignAddition
            {...label}
            options={{
                ...label.options,
                value: "Outlaw\noutlaw",
                errors: ["outlaw is listed twice."],
            }}
        />,
    );
    expect(screen.getByText("outlaw is listed twice.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Options *" })
            .value,
    ).toBe("Outlaw\noutlaw");
});

it("keeps the submit control busy after the form is sent", () => {
    render(<CampaignAddition {...counter} />);
    const { form } = submitted("Add counter");
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Add counter" })
            .disabled,
    ).toBe(true);
});

afterEach(() => {
    history.replaceState(null, "", "/");
    sessionStorage.clear();
    vi.unstubAllGlobals();
});
it("keeps the starting value when a counter name is taken", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                Response.json(
                    { errors: { name: ["Name taken."] } },
                    { status: 422 },
                ),
            ),
    );
    render(<CampaignAddition {...counter} />);
    fireEvent.change(screen.getByRole("spinbutton"), {
        target: { value: "9" },
    });
    fireEvent.submit(submitted("Add counter").form);
    expect(await screen.findByText("Name taken.")).toBeTruthy();
    expect(screen.getByRole("spinbutton")).toHaveProperty("value", "9");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
});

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
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.setAttribute("open", "");
        },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.removeAttribute("open");
        },
    });
    return render(<CampaignSettings {...page} />);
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

it("shows errors beside options and keeps the label name", async () => {
    const request = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { errors: { options: ["Outlaw is listed twice."] } },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", request);
    render(<CampaignAddition {...label} />);
    fireEvent.submit(submitted("Add label").form);
    expect(await screen.findByText("Outlaw is listed twice.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(screen.getByLabelText("Name *")).toHaveProperty(
        "value",
        "Alignment",
    );
    const options = screen.getByLabelText("Options *");
    expect(options.getAttribute("aria-invalid")).toBe("true");
    fireEvent.change(options, { target: { value: "Outlaw" } });
    expect(screen.queryByText("Outlaw is listed twice.")).toBeNull();
    expect(request.mock.calls[0][0]).toBe(label.action);
});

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
    fireEvent.click(screen.getByRole("button", { name: "Archive label" }));
    const restore = await screen.findByRole("link", {
        name: "Unarchive Alignment",
    });
    await waitFor(() => expect(document.activeElement).toBe(restore));
    expect(toasts).toEqual(["Saved."]);
    fireEvent.click(restore);
    expect(await screen.findByText("Ash Wolves")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Unarchive label" }));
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
