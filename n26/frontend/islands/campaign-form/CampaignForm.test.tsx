import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import { expect, it, vi, afterEach, beforeEach } from "vitest";
import { captureSuccessToasts } from "../../test/toasts";
import { CampaignPage } from "./CampaignPage";
import { CampaignForm, type CampaignFormProps } from "./CampaignForm";

const fields = { description: "", errors: [] };
const props: CampaignFormProps = {
    action: "/n26/campaigns/new/",
    csrfToken: "csrf",
    viewer: "77",
    revision: "",
    requestKey: "setup",
    cancelHref: "/n26/campaigns/",
    submitLabel: "Set up campaign",
    errors: [],
    name: { ...fields, label: "Campaign name", value: "Dust Falls" },
    budget: { ...fields, label: "Gang budget", value: "1000" },
    summary: {
        id: "summary",
        name: "summary",
        initialValue: "<p>Summary</p>",
        label: "Summary",
        config: {},
    },
    campaignType: {
        ...fields,
        label: "Campaign type",
        options: [
            {
                pk: "territories",
                name: "Territories",
                description: "Hold and transfer territories.",
                details: ["Each territory has one holder."],
                checked: true,
            },
            {
                pk: "reputation",
                name: "Reputation",
                description: "Record reputation.",
                details: ["Each gang starts with reputation."],
                checked: false,
            },
        ],
    },
};

it("posts the chosen campaign type, a deliberate zero and the summary directly", () => {
    render(<CampaignForm {...props} />);
    fireEvent.click(screen.getByRole("radio", { name: /Reputation/ }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "Gang budget" }), {
        target: { value: "0" },
    });
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Set up campaign",
    }).form!;
    const data = new FormData(form);
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(props.action);
    expect(data.get("campaign_type")).toBe("reputation");
    expect(data.get("budget")).toBe("0");
    expect(data.get("summary")).toBe("<p>Summary</p>");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
});

it("selects a campaign type when its grant details are clicked", () => {
    render(<CampaignForm {...props} />);
    fireEvent.click(screen.getByText("Each gang starts with reputation."));
    const selected = screen.getByRole<HTMLInputElement>("radio", {
        name: /Reputation.*Each gang starts with reputation/,
    });
    expect(selected.checked).toBe(true);
    expect(new FormData(selected.form!).get("campaign_type")).toBe(
        "reputation",
    );
});

it("posts the settings fields with an empty budget and unchecked territories", () => {
    render(
        <CampaignForm
            {...props}
            action="/n26/campaigns/1/edit/"
            submitLabel="Save campaign"
            campaignType={undefined}
            budget={{ ...props.budget, value: "" }}
            status={{
                ...fields,
                label: "Status",
                value: "in_progress",
                options: [["in_progress", "In progress"]],
            }}
            startingFromPool={{
                ...fields,
                label: "Allocate starting territories from the existing pool",
                checked: false,
            }}
        />,
    );
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save campaign",
    }).form!;
    const data = new FormData(form);
    expect(form.method).toBe("post");
    expect(data.get("campaign_type")).toBeNull();
    expect(data.get("status")).toBe("in_progress");
    expect(data.get("starting_from_pool")).toBe("");
    expect(data.get("budget")).toBe("");
    const checkbox = screen.getByRole("checkbox", {
        name: "Allocate starting territories from the existing pool",
    });
    fireEvent.click(checkbox);
    expect(new FormData(form).get("starting_from_pool")).toBe("on");
});

const edit = "/n26/campaigns/dust/edit/";
const general: CampaignFormProps = {
    ...props,
    action: edit,
    cancelHref: "/n26/campaigns/dust/",
    name: { ...props.name, value: "Dust Falls" },
    campaignType: undefined,
    status: {
        ...fields,
        label: "Status",
        value: "active",
        options: [["active", "In progress"]],
    },
    startingFromPool: { ...fields, label: "Use the pool", checked: true },
    requestKey: "one",
    revision: "first",
    submitLabel: "Save campaign",
};
const shell = {
    listHref: "/n26/campaigns/",
    owner: { name: "Arbitrator" },
    campaign: { name: "Dust Falls", href: general.cancelHref },
    tabs: [
        { id: "general" as const, label: "General", href: edit },
        {
            id: "counters-and-labels" as const,
            label: "Counters and labels",
            href: edit + "?tab=counters-and-labels",
        },
        {
            id: "asset-types" as const,
            label: "Asset types",
            href: edit + "?tab=asset-types",
        },
    ],
    switcher: {
        heading: "Campaigns",
        menuLabel: "Switch campaign",
        placeholder: "Search",
        items: [],
    },
};
const next = {
    ...general,
    name: { ...props.name, value: "New name" },
    requestKey: "second",
    revision: "second revision",
};
const fetcher = vi.fn();
function openGeneral(form: CampaignFormProps = general) {
    history.replaceState(null, "", edit);
    return render(<CampaignPage {...shell} {...form} tab="general" />);
}
function respond(data: unknown, status = 200) {
    fetcher.mockResolvedValueOnce(Response.json(data, { status }));
}
const save = () =>
    fireEvent.click(screen.getByRole("button", { name: "Save campaign" }));
const nameField = () =>
    screen.getByRole<HTMLInputElement>("textbox", { name: "Campaign name *" });
const bodyAt = (index: number) =>
    fetcher.mock.calls[index][1].body as URLSearchParams;
const choose = (name: string) =>
    fireEvent.click(screen.getByRole("tab", { name }));

beforeEach(() => {
    vi.stubGlobal("fetch", fetcher.mockReset());
});
afterEach(() => {
    sessionStorage.clear();
    history.replaceState(null, "", "/");
    vi.unstubAllGlobals();
    document.title = "";
});

it("sets up a campaign and navigates only after a confirmed response", async () => {
    const onNavigate = vi.fn();
    respond(
        {
            errors: {
                campaign_type: ["Choose a campaign type."],
                name: ["Enter a name."],
            },
        },
        422,
    );
    respond({ requestKey: "setup", nextUrl: "/n26/campaigns/new-league/" });
    render(
        <CampaignPage
            {...props}
            owner={shell.owner}
            listHref={shell.listHref}
            tab="new"
            onNavigate={onNavigate}
        />,
    );
    const send = screen.getByRole("button", { name: "Set up campaign" });
    fireEvent.change(nameField(), { target: { value: "" } });
    fireEvent.click(send);
    await screen.findByText("Please fix 2 issues in the form.");
    expect(nameField().getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Choose a campaign type.")).toBeTruthy();
    expect(onNavigate).not.toHaveBeenCalled();
    fireEvent.change(nameField(), { target: { value: "New league" } });
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: /Reputation/ }));
    fireEvent.click(send);
    fireEvent.click(send);
    await waitFor(() =>
        expect(onNavigate).toHaveBeenCalledWith("/n26/campaigns/new-league/"),
    );
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(bodyAt(1).get("campaign_type")).toBe("reputation");
    expect(bodyAt(1).get("request_key")).toBe("setup");
});

it("saves edited settings in place and refreshes the campaign name", async () => {
    const toasts = captureSuccessToasts();
    respond({ message: "Saved New name.", form: next, requestKey: "one" });
    respond({
        message: "Saved.",
        form: { ...next, requestKey: "third" },
        requestKey: "second",
    });
    openGeneral();
    fireEvent.change(nameField(), { target: { value: "  New name " } });
    fireEvent.click(screen.getByRole("checkbox"));
    save();
    await screen.findByRole("heading", { name: "Edit New name" });
    expect(nameField().value).toBe("New name");
    expect(document.title).toBe("Edit New name | Gyrinx");
    expect(toasts).toEqual(["Saved New name."]);
    expect(bodyAt(0).get("starting_from_pool")).toBe("");
    expect(location.pathname).toBe(edit);
    save();
    await waitFor(() => expect(toasts).toHaveLength(2));
    expect(bodyAt(1).get("revision")).toBe(next.revision);
    expect(bodyAt(1).get("request_key")).toBe(next.requestKey);
});

it("keeps a draft through slow reads, unavailable tabs and history", async () => {
    let finish!: (r: Response) => void;
    fetcher.mockReturnValueOnce(
        new Promise<Response>((resolve) => {
            finish = resolve;
        }),
    );
    fetcher.mockRejectedValueOnce(new Error("Offline"));
    respond({ types: [], addHref: "/new/", shared: "Read only." });
    openGeneral();
    fireEvent.change(nameField(), { target: { value: "Draft" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Summary" }), {
        target: { value: "A longer summary" },
    });
    choose("Counters and labels");
    choose("Asset types");
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    await screen.findByRole("link", { name: "Add asset type" });
    await act(async () => finish(Response.json({ kind: "settings" })));
    expect(screen.getByRole("link", { name: "Add asset type" })).toBeTruthy();
    expect(location.search).toBe("?tab=asset-types");
    act(() => {
        history.replaceState(null, "", edit);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(nameField().value).toBe("Draft");
    expect(screen.getByRole("textbox", { name: "Summary" })).toHaveProperty(
        "value",
        "A longer summary",
    );
    expect(fetcher).toHaveBeenCalledTimes(3);
});

it("shows the current settings beside the frozen draft before reviewing edits", async () => {
    const current = { ...next, budget: { ...next.budget, value: "850" } };
    respond(
        {
            code: "revision_conflict",
            requestKey: "one",
            current,
            summary: ["Saved text"],
            errors: { __all__: ["Changed settings."] },
        },
        409,
    );
    openGeneral();
    fireEvent.change(nameField(), { target: { value: "My draft" } });
    save();
    await screen.findByText("Saved text");
    expect(document.activeElement).toBe(
        screen.getByRole("region", { name: "Saved settings" }),
    );
    expect(nameField().matches(":disabled")).toBe(true);
    expect(nameField().value).toBe("My draft");
    expect(screen.getByText("New name")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Review my edits" }));
    expect(document.activeElement).toBe(nameField());
    expect(nameField().value).toBe("My draft");
    expect(nameField().matches(":disabled")).toBe(false);
    expect(screen.getByRole("spinbutton")).toHaveProperty("value", "850");
    expect(fetcher).toHaveBeenCalledTimes(1);
});

it("can discard the draft for the saved settings without writing again", async () => {
    respond(
        {
            code: "revision_conflict",
            requestKey: "one",
            current: next,
            summary: [],
            errors: { __all__: ["Changed settings."] },
        },
        409,
    );
    openGeneral();
    fireEvent.change(nameField(), { target: { value: "Unsaved name" } });
    save();
    fireEvent.click(
        await screen.findByRole("button", { name: "Use saved settings" }),
    );
    expect(nameField().value).toBe("New name");
    expect(document.activeElement).toBe(nameField());
    expect(fetcher).toHaveBeenCalledTimes(1);
});

it("recovers the exact submitted settings after a lost reply with a fresh token", async () => {
    fetcher.mockRejectedValueOnce(new Error("Lost response"));
    respond({ errors: { __all__: ["Could not match the save."] } }, 409);
    respond({ message: "Saved.", form: next, requestKey: "one" });
    const previous = openGeneral();
    fireEvent.change(nameField(), { target: { value: "Retained" } });
    fireEvent.change(screen.getByRole("spinbutton"), {
        target: { value: "0" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    save();
    await screen.findByRole("button", { name: "Retry save" });
    previous.unmount();
    openGeneral({ ...next, requestKey: "reopened", csrfToken: "fresh" });
    expect(nameField().value).toBe("Retained");
    expect(screen.getByRole("checkbox")).toHaveProperty("checked", false);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await screen.findByText("Could not match the save.");
    expect(nameField().matches(":disabled")).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await waitFor(() => expect(nameField().matches(":disabled")).toBe(false));
    const first = Object.fromEntries(bodyAt(0));
    expect(Object.fromEntries(bodyAt(1))).toEqual({
        ...first,
        csrfmiddlewaretoken: "fresh",
    });
    expect(String(bodyAt(1))).toEqual(String(bodyAt(2)));
    expect(nameField().value).toBe("New name");
});

it("allows corrections after a lost validation reply only for a confirmed rejection of this request", async () => {
    fetcher.mockRejectedValueOnce(new Error("Lost validation"));
    const errors = { name: ["Enter a name."] };
    respond({ requestKey: "different", terminal: true, errors }, 422);
    respond({ requestKey: "one", terminal: false, errors }, 422);
    respond({ requestKey: "one", terminal: true, errors }, 422);
    respond({ requestKey: "one", message: "Saved.", form: next });
    const view = openGeneral();
    fireEvent.change(nameField(), { target: { value: "" } });
    save();
    await screen.findByRole("button", { name: "Retry save" });
    view.unmount();
    openGeneral({ ...general, requestKey: "fresh" });
    for (const attempt of [1, 2]) {
        fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
        await screen.findByText(/The earlier save is still unconfirmed/);
        expect(nameField().matches(":disabled")).toBe(true);
        expect(bodyAt(attempt).get("request_key")).toBe("one");
    }
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await screen.findByRole("button", { name: "Save campaign" });
    expect(nameField().matches(":disabled")).toBe(false);
    expect(nameField().getAttribute("aria-invalid")).toBe("true");
    fireEvent.change(nameField(), { target: { value: "New name" } });
    save();
    await screen.findByRole("heading", { name: "Edit New name" });
    expect(bodyAt(4).get("name")).toBe("New name");
});

it("keeps only the fields actually edited when reviewing a recovered draft", async () => {
    const current = { ...next, budget: { ...next.budget, value: "850" } };
    fetcher.mockRejectedValueOnce(new Error("Lost response"));
    respond(
        {
            code: "revision_conflict",
            requestKey: "one",
            current,
            summary: [],
            errors: { __all__: ["Changed settings."] },
        },
        409,
    );
    const view = openGeneral();
    fireEvent.change(nameField(), { target: { value: "My edit" } });
    save();
    await screen.findByRole("button", { name: "Retry save" });
    view.unmount();
    openGeneral({ ...current, requestKey: "fresh" });
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    fireEvent.click(
        await screen.findByRole("button", { name: "Review my edits" }),
    );
    expect(nameField().value).toBe("My edit");
    expect(screen.getByRole("spinbutton")).toHaveProperty("value", "850");
    expect(nameField().matches(":disabled")).toBe(false);
    expect(bodyAt(0).has("__workflow_labels")).toBe(false);
    expect(bodyAt(1).has("__workflow_labels")).toBe(false);
});
