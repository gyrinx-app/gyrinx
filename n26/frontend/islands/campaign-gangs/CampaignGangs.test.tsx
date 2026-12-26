import { captureSuccessToasts } from "../../test/toasts";
import {
    act,
    fireEvent,
    render,
    screen,
    within,
    waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { CampaignGangs } from "./CampaignGangs";
import {
    guardDialogSubmission,
    mount as mountCampaignGangs,
    openCampaignDialog,
} from "./entry";
import {
    actionHref,
    readView,
    tableGroups,
    type CampaignGangsProps,
    type Gang,
} from "./table";

function gang(
    name: string,
    rating: number,
    credits: number | null,
    label: string,
    reputation: number | null,
): Gang {
    return {
        id: name,
        name,
        type: "Escher",
        artwork: "",
        owner: null,
        colour: "#00aa00",
        href: `/gang/${name}/`,
        rating,
        credits,
        wealth: rating,
        creditsHref: "",
        removeHref: `/remove/${name}/`,
        overBudget: name === "Beta",
        labels: [label],
        assets: [
            {
                label: "Territories",
                names: [{ name: "Settlement", count: 1, text: "Settlement" }],
            },
        ],
        rolls: [
            {
                label: "Roll starting territory",
                href: `/campaign/?starting=${name}&type=territory`,
            },
        ],
        counters: [
            reputation === null
                ? null
                : {
                      name: "Reputation",
                      id: name,
                      value: reputation,
                      adjustHref: `/tally/${name}/?back=old`,
                      income: null,
                  },
        ],
        sortValues: {
            name: name.toLowerCase(),
            type: "escher",
            owner: null,
            rating,
            credits,
            wealth: rating,
            "counter:rep": reputation,
            "label:division": label.toLowerCase() || null,
        },
    };
}
function props(): CampaignGangsProps {
    return {
        href: "/campaign/",
        sort: "name",
        group: "",
        defaultGroup: "label:division",
        counters: [{ token: "counter:rep", label: "Reputation" }],
        labels: [
            {
                token: "label:division",
                label: "Division",
                colours: { Upper: "#ee0000" },
            },
        ],
        gangs: [
            gang("Beta", 200, null, "Lower", null),
            gang("Alpha", 100, 10, "Upper", 3),
            gang("Gamma", 300, 20, "", 1),
        ],
        badges: {},
        artwork: {},
    };
}
function gangNames() {
    return screen
        .getAllByRole("link")
        .filter((link) => link.getAttribute("href")?.startsWith("/gang/"))
        .map((link) => link.textContent?.replaceAll("\u2060", "") ?? "");
}
beforeEach(() => {
    window.history.replaceState(null, "", "/campaign/");
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

test("a long player link can wrap inside the gang heading", () => {
    const data = props();
    const name = "TheAshWasteArbitratorForDistrictTwentyTwoEast";
    data.gangs[0].owner = { name, href: "/u/arb/", badge: null };
    render(<CampaignGangs {...data} onOpenDialog={vi.fn()} />);
    const player = screen.getByRole("link", { name });
    expect(player.getAttribute("href")).toBe("/u/arb/");
    expect(player.classList.contains("wrap-anywhere")).toBe(true);
});

test("keeps comma-containing asset names and repeated names as separate list items", () => {
    const data = props();
    data.gangs = [data.gangs[0]];
    data.gangs[0].assets = [
        {
            label: "Territories",
            names: [
                { name: "Ruins, North", count: 1, text: "Ruins, North" },
                { name: "Shop", count: 2, text: "Shop (x2)" },
            ],
        },
    ];
    render(<CampaignGangs {...data} onOpenDialog={vi.fn()} />);
    const names = screen.getByRole("list", { name: "Territories" });
    expect(
        within(names)
            .getAllByRole("listitem")
            .map(
                (item) =>
                    within(item).getByText(/Ruins, North|Shop \(x2\)/)
                        .textContent,
            ),
    ).toEqual(["Ruins, North", "Shop (x2)"]);
    expect(
        within(names)
            .getAllByText("·")
            .every((dot) => dot.getAttribute("aria-hidden") === "true"),
    ).toBe(true);
});

test("empty asset groups keep the existing dash without an empty list", () => {
    const data = props();
    data.gangs = [data.gangs[0]];
    data.gangs[0].assets = [{ label: "Territories", names: [] }];
    render(<CampaignGangs {...data} onOpenDialog={vi.fn()} />);
    expect(screen.queryByRole("list", { name: "Territories" })).toBeNull();
    expect(
        screen.getByText("Territories").parentElement?.textContent,
    ).toContain("—");
});

test("one gang without groups needs no table controls", () => {
    const data = props();
    data.gangs = [data.gangs[0]];
    render(<CampaignGangs {...data} labels={[]} onOpenDialog={vi.fn()} />);
    expect(gangNames()).toEqual(["Beta"]);
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByRole("link", { name: "Rating" })).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
});

test("sorts in place, writes the URL and keeps keyboard focus on the same heading", async () => {
    const user = userEvent.setup();
    const push = vi.spyOn(window.history, "pushState");
    render(<CampaignGangs {...props()} onOpenDialog={vi.fn()} />);
    const heading = screen.getByRole("link", { name: "Rating" });
    heading.focus();
    await user.keyboard("{Enter}");
    expect(gangNames()).toEqual(["Alpha", "Beta", "Gamma"]);
    await user.keyboard("{Enter}");
    expect(gangNames()).toEqual(["Gamma", "Beta", "Alpha"]);
    expect(document.activeElement).toBe(heading);
    expect(window.location.search).toBe("?sort=-rating&group=");
    expect(push).toHaveBeenCalledTimes(2);
    expect(heading.closest("th")?.getAttribute("aria-sort")).toBe("descending");
    expect(screen.getByRole("status").textContent).toContain(
        "Sorted by Rating, descending.",
    );
});
test("picker changes apply immediately and Back/Forward restore the URL view", async () => {
    const user = userEvent.setup();
    render(<CampaignGangs {...props()} onOpenDialog={vi.fn()} />);
    await user.selectOptions(screen.getByLabelText("Sort by"), "-counter:rep");
    await user.selectOptions(
        screen.getByLabelText("View groups by"),
        "label:division",
    );
    expect(
        screen
            .getByRole("rowheader", { name: "Upper · 1 gang" })
            .getAttribute("style"),
    ).toContain("rgb(238, 0, 0)");
    expect(gangNames()).toEqual(["Beta", "Alpha", "Gamma"]);
    expect(
        screen.getByRole("rowheader", { name: "Not set · 1 gang" }),
    ).toBeTruthy();
    act(() => {
        window.history.replaceState(null, "", "/campaign/?sort=-rating&group=");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(gangNames()).toEqual(["Gamma", "Beta", "Alpha"]);
    expect(
        screen.getByLabelText("View groups by").getAttribute("value"),
    ).toBeNull();
    expect(
        (screen.getByLabelText("View groups by") as HTMLSelectElement).value,
    ).toBe("");
    act(() => {
        window.history.replaceState(null, "", "/campaign/");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(
        (screen.getByLabelText("View groups by") as HTMLSelectElement).value,
    ).toBe("label:division");
});
test("keeps absent counters and unlimited credits last in both directions", () => {
    const data = props();
    for (const sort of ["credits", "-credits", "counter:rep", "-counter:rep"]) {
        const groups = tableGroups(data, { sort, group: "" });
        expect(groups[0].gangs.at(-1)?.name).toBe("Beta");
    }
});
test("stable tokens survive columns being added or removed and missing selections fall back", () => {
    const data = props();
    const search = "?sort=-counter:rep&group=label:division";
    data.counters.unshift({ token: "counter:earlier", label: "Earlier" });
    data.labels.unshift({
        token: "label:earlier",
        label: "Earlier",
        colours: {},
    });
    expect(readView(data, search)).toEqual({
        sort: "-counter:rep",
        group: "label:division",
    });
    data.counters.shift();
    data.labels.shift();
    expect(readView(data, search)).toEqual({
        sort: "-counter:rep",
        group: "label:division",
    });
    data.counters = [];
    data.labels = [];
    expect(readView(data, search)).toEqual({ sort: "name", group: "" });
});
test("an explicit empty group overrides the arbitrator default and old tokens are recognised", () => {
    const data = props();
    expect(readView(data, "?group=").group).toBe("");
    expect(readView(data, "?sort=-counter-0&group=label-0")).toEqual({
        sort: "-counter:rep",
        group: "label:division",
    });
});

test("takes ownership of history after an HTMX dialog so Back restores the mounted table", async () => {
    window.history.replaceState({ htmx: true, other: 123 }, "", "/campaign/");
    const push = vi.spyOn(window.history, "pushState");
    const user = userEvent.setup();
    render(<CampaignGangs {...props()} onOpenDialog={vi.fn()} />);
    expect(window.history.state).toEqual({ htmx: false, other: 123 });
    await user.selectOptions(screen.getByLabelText("Sort by"), "-rating");
    expect(push.mock.calls[0][0]).toEqual({ htmx: false, other: 123 });
});
test("grouping hides only that label; over budget stays first and all assets remain visible", async () => {
    const user = userEvent.setup();
    render(<CampaignGangs {...props()} onOpenDialog={vi.fn()} />);
    const row = screen.getByRole("link", { name: "Beta" }).closest("tbody")!;
    expect(
        row.querySelector("tr:last-child td > div")?.firstElementChild
            ?.textContent,
    ).toBe("Over budget");
    expect(within(row).getByText("Lower")).toBeTruthy();
    await user.selectOptions(
        screen.getByLabelText("View groups by"),
        "label:division",
    );
    const grouped = screen
        .getByRole("link", { name: "Beta" })
        .closest("tbody")!;
    expect(within(grouped).queryByText("Lower")).toBeNull();
    expect(within(grouped).getByText("Settlement")).toBeTruthy();
    await user.selectOptions(screen.getByLabelText("View groups by"), "");
    expect(screen.getByText("Lower")).toBeTruthy();
});
test("counter and roll links open outside dialogs with the latest view and native modified clicks remain links", async () => {
    const user = userEvent.setup();
    const open = vi.fn().mockResolvedValue(undefined);
    render(<CampaignGangs {...props()} onOpenDialog={open} />);
    await user.selectOptions(screen.getByLabelText("Sort by"), "-rating");
    const pencil = screen.getByRole("link", {
        name: "Edit Reputation for Alpha",
    });
    await user.click(pencil);
    expect(open).toHaveBeenCalledWith(
        "/tally/Alpha/?back=%2Fcampaign%2F%3Fsort%3D-rating%26group%3D%23gangs",
    );
    const roll = screen.getAllByRole("link", {
        name: "Roll starting territory",
    })[0];
    fireEvent.click(roll, { ctrlKey: true });
    expect(open).toHaveBeenCalledTimes(1);
    await user.click(roll);
    expect(open.mock.calls[1][0]).toContain("sort=-rating&group=");
});
test("reports dialog failures and disables duplicate requests while waiting", async () => {
    const user = userEvent.setup();
    let reject: (reason: Error) => void = () => {};
    const open = vi.fn().mockImplementation(
        () =>
            new Promise((_, fail) => {
                reject = fail;
            }),
    );
    render(<CampaignGangs {...props()} onOpenDialog={open} />);
    const pencil = screen.getByRole("link", {
        name: "Edit Reputation for Alpha",
    });
    await user.click(pencil);
    await user.click(pencil);
    expect(open).toHaveBeenCalledTimes(1);
    await act(async () => {
        reject(new Error("Offline"));
    });
    expect(screen.getByRole("alert").textContent).toContain(
        "The form could not load.",
    );
});
test("keeps the view fixed until a pending dialog response arrives", async () => {
    const user = userEvent.setup();
    let finish: () => void = () => {};
    const open = vi.fn(
        () =>
            new Promise<void>((resolve) => {
                finish = resolve;
            }),
    );
    render(<CampaignGangs {...props()} onOpenDialog={open} />);
    await user.click(
        screen.getByRole("link", { name: "Edit Reputation for Alpha" }),
    );
    expect(
        (screen.getByLabelText("Sort by") as HTMLSelectElement).disabled,
    ).toBe(true);
    expect(
        (screen.getByLabelText("View groups by") as HTMLSelectElement).disabled,
    ).toBe(true);
    await user.click(screen.getByRole("link", { name: "Rating" }));
    expect(window.location.search).toBe("");
    expect(gangNames()).toEqual(["Alpha", "Beta", "Gamma"]);
    await act(async () => finish());
    await user.click(screen.getByRole("link", { name: "Rating" }));
    expect(window.location.search).toBe("?sort=rating&group=");
});
test("headers associate each value with the gang, group and column", async () => {
    const user = userEvent.setup();
    render(<CampaignGangs {...props()} onOpenDialog={vi.fn()} />);
    await user.selectOptions(
        screen.getByLabelText("View groups by"),
        "label:division",
    );
    const row = screen.getByRole("link", { name: "Alpha" }).closest("tbody")!;
    const ids = row.querySelector("td")!.getAttribute("headers")!.split(" ");
    expect(ids.map((id) => document.getElementById(id)?.textContent)).toEqual([
        "Alpha\u2060Escher",
        "Rating",
        "Upper\u2060 · 1 gang",
    ]);
});
test("a counter redraw returns keyboard focus to its pencil", () => {
    render(
        <CampaignGangs
            {...props()}
            focusCounter="Alpha"
            onOpenDialog={vi.fn()}
        />,
    );
    expect(document.activeElement).toBe(
        screen.getByRole("link", { name: "Edit Reputation for Alpha" }),
    );
});

test("history restoration dismisses outside dialogs without restoring their saved return URL", () => {
    const host = document.createElement("div");
    const outside = document.createElement("div");
    outside.id = "n26-campaign-state-dialog-host";
    const dialog = document.createElement("dialog");
    dialog.setAttribute("open", "");
    dialog.close = vi.fn();
    outside.append(dialog);
    document.body.append(host, outside);
    let dispose: () => void = () => {};
    act(() => {
        dispose = mountCampaignGangs(host, props());
    });
    act(() => {
        window.history.replaceState(null, "", "/campaign/?sort=-rating&group=");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(dialog.close).toHaveBeenCalledWith("n26-history");
    expect(gangNames()).toEqual(["Gamma", "Beta", "Alpha"]);
    act(() => dispose());
    dialog.close = vi.fn();
    window.dispatchEvent(new PopStateEvent("popstate"));
    expect(dialog.close).not.toHaveBeenCalled();
    host.remove();
    outside.remove();
});

test.each([false, true])(
    "a delayed submission refreshes completed writes at the current view only after navigation (%s)",
    (navigated) => {
        window.history.replaceState(null, "", "/tally/Alpha/?back=rating");
        const form = document.createElement("form");
        document.body.append(form);
        const refresh = vi.fn();
        guardDialogSubmission(form, refresh);
        if (navigated) {
            window.history.replaceState(
                null,
                "",
                "/campaign/?sort=name&group=",
            );
            form.remove();
        }
        const response = new CustomEvent("htmx:beforeOnLoad", {
            cancelable: true,
        });
        form.dispatchEvent(response);
        expect(response.defaultPrevented).toBe(navigated);
        expect(refresh).toHaveBeenCalledTimes(navigated ? 1 : 0);
        if (navigated) expect(window.location.search).toBe("?sort=name&group=");
        form.remove();
    },
);

test("the outside dialog bridge keeps all swaps out of the React children and rejects login responses", async () => {
    const source = document.createElement("div");
    source.id = "n26-campaign-gangs";
    document.body.append(source);
    const ajax = vi.fn().mockImplementation(async () => {
        source.dispatchEvent(
            new CustomEvent("htmx:beforeOnLoad", {
                detail: {
                    xhr: {
                        status: 200,
                        getResponseHeader: () => "/campaign/?starting=Alpha",
                    },
                },
            }),
        );
    });
    vi.stubGlobal("htmx", { ajax });
    await openCampaignDialog(source, "/campaign/?starting=Alpha");
    expect(ajax).toHaveBeenCalledWith("GET", "/campaign/?starting=Alpha", {
        source,
        swap: "none",
    });
    let stale: CustomEvent;
    ajax.mockImplementation(async () => {
        window.history.replaceState(null, "", "/campaign/?sort=-rating&group=");
        stale = new CustomEvent("htmx:beforeOnLoad", {
            cancelable: true,
            detail: {
                xhr: { status: 200, getResponseHeader: () => "/old-dialog/" },
            },
        });
        source.dispatchEvent(stale);
    });
    await expect(openCampaignDialog(source, "/tally/Alpha/")).rejects.toThrow(
        "Dialog unavailable",
    );
    expect(stale!.defaultPrevented).toBe(true);
    ajax.mockImplementation(async () => undefined);
    await expect(openCampaignDialog(source, "/tally/Alpha/")).rejects.toThrow(
        "Dialog unavailable",
    );
    source.remove();
});

test("gang actions retain the independent inventory preferences", () => {
    window.history.replaceState(
        null,
        "",
        "/campaign/?asset_sort=-income&asset_group=",
    );
    expect(
        actionHref("/campaign/?starting=one", { sort: "-rating", group: "" }),
    ).toBe(
        "/campaign/?starting=one&asset_sort=-income&asset_group=&sort=-rating&group=",
    );
});

test("cancelled inventory dialogs keep modified gang header navigation on the campaign", () => {
    const returnUrl =
        "/campaign/?sort=name&group=&asset_sort=-income&asset_group=status";
    window.history.replaceState({}, "", returnUrl);
    render(<CampaignGangs {...props()} onOpenDialog={vi.fn()} />);
    const request = {};
    act(() => {
        window.history.replaceState(
            {},
            "",
            "/asset/one/assign/?sort=name&group=&asset_sort=-income&asset_group=status",
        );
        window.dispatchEvent(
            new CustomEvent("n26:campaign-dialog-request", {
                detail: { request, pending: true },
            }),
        );
    });
    act(() => {
        window.dispatchEvent(
            new CustomEvent("n26:campaign-dialog-request", {
                detail: { request, pending: false },
            }),
        );
    });
    window.history.replaceState({}, "", returnUrl);
    const header = screen.getByRole("link", { name: "Rating" });
    expect(header.getAttribute("href")).toBe(
        "/campaign/?sort=rating&group=&asset_sort=-income&asset_group=status#gangs",
    );
    fireEvent.click(header, { metaKey: true });
    expect(window.location.pathname + window.location.search).toBe(returnUrl);
});

test("saving a counter refreshes sorted rows and returns focus to its pencil", async () => {
    const toasts = captureSuccessToasts();
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    const user = userEvent.setup();
    const table = props();
    table.gangs[1] = gang("Alpha", 100, 10, "Upper", 0);
    table.focusCounter = "Alpha";
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            Response.json({
                table,
                value: 0,
                recorded: 0,
                notice: "Reputation changed to 0.",
                requestKey: "key",
            }),
        ),
    );
    const loadCounter = async () => ({
        value: 3,
        recorded: 3,
        maximum: 1000,
        change: "",
        errors: [],
        page: {
            title: "Edit Reputation",
            csrfToken: "csrf",
            action: "/tally/Alpha/",
            back: "/campaign/",
            cancelUrl: "/campaign/",
            breadcrumbs: [],
            requestKey: "key",
            recoveryKey: "test-alpha",
            submitLabel: "Save",
        },
    });
    render(
        <CampaignGangs
            {...props()}
            loadCounter={loadCounter}
            onOpenDialog={vi.fn()}
        />,
    );
    await user.selectOptions(screen.getByLabelText("Sort by"), "-counter:rep");
    const pencil = () =>
        screen.getByRole("link", { name: "Edit Reputation for Alpha" });
    await user.click(pencil());
    await user.type(await screen.findByRole("spinbutton"), "-3");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(toasts).toEqual(["Reputation changed to 0."]));
    expect(gangNames()).toEqual(["Gamma", "Alpha", "Beta"]);
    await waitFor(() => expect(document.activeElement).toBe(pencil()));
});

function labelTable() {
    const table = props();
    table.sort = "-rating";
    table.group = "label:division";
    table.gangs[0].labelHrefs = ["/choose/Beta/"];
    return table;
}
function showLabels(query = "") {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    history.replaceState(
        null,
        "",
        "/campaign/?sort=-rating&group=label%3Adivision&asset_sort=-income&asset_group=holder" +
            query +
            "#gangs",
    );
    render(<CampaignGangs {...labelTable()} onOpenDialog={vi.fn()} />);
}
function choice() {
    return Response.json({
        action: "/choose/Beta/",
        commandHref: "/choose/Beta/command/?dialog=campaign&display=table",
        title: "Division",
        gangName: "Beta",
        csrfToken: "csrf",
        requestKey: "pick",
        revision: "before",
        recoveryKey: "beta-label",
        back: "/campaign/?sort=-rating&group=label%3Adivision&asset_sort=-income&asset_group=holder#gangs",
        offer: {
            takesSeveral: false,
            groups: [
                {
                    options: [
                        {
                            key: "up",
                            name: "Upper",
                            current: false,
                            control: "",
                        },
                        {
                            key: "down",
                            name: "Lower",
                            current: true,
                            control: "",
                        },
                    ],
                },
            ],
        },
    });
}
function moved() {
    const table = labelTable();
    table.gangs[0].labels = ["Upper"];
    table.gangs[0].sortValues["label:division"] = "upper";
    return Response.json({
        requestKey: "pick",
        table,
        notice: "Beta joined Upper.",
    });
}
const editLabel = () =>
    screen.getByRole("link", { name: "Edit Division for Beta" });
const saveLabel = () => screen.getByRole("button", { name: "Save" });

test("edits the grouped label and moves the gang without losing table preferences", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(choice())
        .mockResolvedValueOnce(moved());
    vi.stubGlobal("fetch", fetchMock);
    showLabels();
    expect(
        screen.queryByRole("link", { name: "Edit Division for Alpha" }),
    ).toBeNull();
    expect(gangNames()).toEqual(["Beta", "Alpha", "Gamma"]);
    const previous = location.href;
    fireEvent.click(editLabel());
    expect(location.search).toContain("edit_label=Beta%3Alabel%3Adivision");
    const upper = await screen.findByRole("radio", { name: "Upper" });
    expect(screen.getByRole("radio", { name: "Lower" })).toHaveProperty(
        "checked",
        true,
    );
    fireEvent.click(upper);
    fireEvent.click(saveLabel());
    await waitFor(() => expect(toasts).toEqual(["Beta joined Upper."]));
    await waitFor(() => expect(editLabel()).toBe(document.activeElement));
    expect(screen.queryByText("Lower")).toBeNull();
    expect(location.href).toBe(previous);
    expect(
        new URL(fetchMock.mock.calls[0][0], location.href).searchParams.get(
            "display",
        ),
    ).toBe("table");
    expect(Object.fromEntries(fetchMock.mock.calls[1][1].body)).toMatchObject({
        thing: "up",
        act: "choose",
        revision: "before",
        request_key: "pick",
        returning:
            "/campaign/?sort=-rating&group=label%3Adivision&asset_sort=-income&asset_group=holder#gangs",
    });
});

test("keeps a rejected choice editable and freezes an uncertain label save until retry", async () => {
    const toasts = captureSuccessToasts();
    const request = vi
        .fn()
        .mockResolvedValueOnce(choice())
        .mockResolvedValueOnce(
            Response.json(
                { errors: { thing: ["Choose an available option."] } },
                { status: 422 },
            ),
        )
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(moved());
    vi.stubGlobal("fetch", request);
    showLabels("&edit_label=Beta%3Alabel%3Adivision");
    const upper = await screen.findByRole("radio", { name: "Upper" });
    fireEvent.click(saveLabel());
    expect(await screen.findByText("Choose an available option.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    fireEvent.click(upper);
    expect(screen.queryByText("Choose an available option.")).toBeNull();
    fireEvent.click(saveLabel());
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(upper.closest("fieldset[disabled]")).toBeTruthy();
    fireEvent.click(retry);
    await waitFor(() => expect(toasts).toEqual(["Beta joined Upper."]));
    expect(String(request.mock.calls[2][1].body)).toEqual(
        String(request.mock.calls[3][1].body),
    );
});

test("drops an archived grouping on review while keeping the inventory view", async () => {
    const table = labelTable();
    table.labels = [];
    table.gangs.forEach((gang) => {
        gang.labels = [];
        gang.labelHrefs = [];
    });
    const request = vi
        .fn()
        .mockResolvedValueOnce(choice())
        .mockResolvedValueOnce(
            Response.json(
                { table, errors: { __all__: ["This label was archived."] } },
                { status: 409 },
            ),
        );
    vi.stubGlobal("fetch", request);
    showLabels();
    fireEvent.click(editLabel());
    fireEvent.click(await screen.findByRole("radio", { name: "Upper" }));
    fireEvent.click(saveLabel());
    fireEvent.click(
        await screen.findByRole("button", { name: "Review changes" }),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(
        screen.queryByRole("link", { name: "Edit Division for Beta" }),
    ).toBeNull();
    const search = new URLSearchParams(location.search);
    expect(search.get("group")).toBe("");
    expect(search.get("asset_sort")).toBe("-income");
    expect(search.get("sort")).toBe("-rating");
});

test("ignores a late label load when the owner goes Back", async () => {
    let resolve!: (response: Response) => void;
    vi.stubGlobal(
        "fetch",
        vi.fn(
            () =>
                new Promise<Response>((done) => {
                    resolve = done;
                }),
        ),
    );
    showLabels();
    const previous = location.href;
    fireEvent.click(editLabel());
    await act(async () => {
        history.replaceState(null, "", previous);
        dispatchEvent(new PopStateEvent("popstate"));
        resolve(choice());
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(location.href).toBe(previous);
});
