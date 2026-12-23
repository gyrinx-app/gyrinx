import { captureSuccessToasts } from "../../test/toasts";
import {
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
    CampaignGangPicker,
    type CampaignGangPickerProps,
} from "./CampaignGangPicker";

const gang = (
    pk: string,
    name: string,
    owner: string,
    wealth: number,
    extra: Partial<CampaignGangPickerProps["gangs"][number]> = {},
) => ({
    pk,
    name,
    href: `/n26/gangs/${pk}/`,
    unlimited: false,
    budgetHref: "",
    owner,
    ownerLink: {
        name: owner,
        href: `/n26/users/@${owner}/`,
        badge: owner === "vex" ? "guilder" : null,
    },
    wealth,
    search: `${name} ${owner}`.toLowerCase(),
    playing: false,
    revision: "revision-" + pk,
    removeHref: "",
    ...extra,
});

const props: CampaignGangPickerProps = {
    action: "/n26/campaigns/one/gangs/add/",
    csrfToken: "csrf",
    requestKey: "first",
    viewer: "9",
    campaignName: "Ash Gates",
    campaignHref: "/n26/campaigns/one/",
    campaignsHref: "/n26/campaigns/",
    owner: { name: "arb", href: "/users/arb/", badge: null },
    budget: 1000,
    errors: [],
    createHref: "",
    gangs: [
        gang("a", "Slag Kings", "vex", 1000),
        gang("b", "Wild Cats", "kesh", 400),
        gang("c", "Ash Rats", "kesh", 900, { playing: true }),
        gang("d", "Free Spirits", "vex", 200, {
            unlimited: true,
            budgetHref: "/n26/gangs/d/edit/#starting-credits",
        }),
    ],
    badges: {
        guilder: {
            label: "Guilder supporter",
            svg: { tag: "svg", props: { viewBox: "0 0 1 1" } },
        },
    },
    playerOptions: [
        { value: "kesh", label: "kesh" },
        { value: "vex", label: "vex" },
    ],
    wealthCeiling: 1000,
};

const rows = () =>
    within(screen.getByRole("list", { name: "Gangs" }))
        .queryAllByRole("listitem")
        .map((row) => within(row).getAllByRole("link")[0].textContent);
const count = () => screen.getByText(/of 4 gangs/).textContent;

beforeEach(() => {
    history.replaceState(null, "", props.action);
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
});

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    history.replaceState(null, "", "/");
});

describe("campaign gang picker", () => {
    it("starts with gangs already in a campaign hidden, and counts what shows", () => {
        render(<CampaignGangPicker {...props} />);
        expect(rows()).toEqual(["Slag Kings", "Wild Cats", "Free Spirits"]);
        expect(count()).toBe("3 of 4 gangs");
    });

    it("shows a playing gang without an Add when the toggle is off", async () => {
        const user = userEvent.setup();
        render(<CampaignGangPicker {...props} />);
        await user.click(
            screen.getByRole("switch", {
                name: "Hide gangs already in a campaign",
            }),
        );
        const ash = screen
            .getByRole("link", { name: "Ash Rats" })
            .closest("li")!;
        expect(within(ash).getByText("In a campaign")).toBeTruthy();
        expect(within(ash).queryByRole("button", { name: "Add" })).toBeNull();
        expect(count()).toBe("4 of 4 gangs");
    });

    it("searches names and owners, ignoring case and spaces", async () => {
        const user = userEvent.setup();
        render(<CampaignGangPicker {...props} />);
        await user.type(
            screen.getByRole("searchbox", { name: "Search gangs" }),
            "  KESH ",
        );
        expect(rows()).toEqual(["Wild Cats"]);
        await user.clear(
            screen.getByRole("searchbox", { name: "Search gangs" }),
        );
        await user.type(
            screen.getByRole("searchbox", { name: "Search gangs" }),
            "zzz",
        );
        expect(rows()).toHaveLength(0);
        expect(screen.getByText("No gangs match that.")).toBeTruthy();
        await user.click(
            screen.getByRole("button", { name: "Show all gangs" }),
        );
        expect(rows()).toHaveLength(4);
        expect(location.search).toBe("?show=all");
    });

    it("narrows to the players applied in the filter", async () => {
        const user = userEvent.setup();
        render(<CampaignGangPicker {...props} />);
        await user.click(screen.getByRole("button", { name: /Player/ }));
        await user.click(
            screen.getByRole("button", { name: "Select only: vex" }),
        );
        const apply = screen.getByRole("button", { name: "Apply filters" });
        apply.focus();
        await user.keyboard("{Enter}");
        expect(rows()).toEqual(["Slag Kings", "Free Spirits"]);
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: /^Player\s*1$/ }),
        );
        expect(location.search).toBe("?player=vex");
    });

    it.each(["gone", "vex"])(
        "keeps results and choices together when a saved link also contains %s",
        async (extra) => {
            const user = userEvent.setup();
            history.replaceState(
                null,
                "",
                props.action + "?player=vex&player=" + extra,
            );
            render(<CampaignGangPicker {...props} />);
            await user.click(screen.getByRole("button", { name: /Player/ }));
            await user.click(
                screen.getByRole("button", { name: "Apply filters" }),
            );
            expect(rows()).toEqual(["Slag Kings", "Free Spirits"]);
            expect(location.search).toBe("?player=vex");
            await user.click(
                screen.getByRole("button", { name: /^Player\s*1$/ }),
            );
            expect(
                screen.getByRole("checkbox", { name: "vex", checked: true }),
            ).toBeTruthy();
            expect(
                screen.getByRole("checkbox", { name: "kesh", checked: false }),
            ).toBeTruthy();
        },
    );

    it.each(["gone", ""])(
        "ignores player=%s when the Player menu is unavailable",
        (name) => {
            history.replaceState(null, "", props.action + "?player=" + name);
            render(
                <CampaignGangPicker
                    {...props}
                    gangs={props.gangs.filter((row) => row.owner === "kesh")}
                    playerOptions={[]}
                />,
            );
            expect(screen.queryByRole("button", { name: /Player/ })).toBeNull();
            expect(rows()).toEqual(["Wild Cats"]);
            expect(screen.getByRole("button", { name: "Add" })).toBeTruthy();
            fireEvent.click(screen.getByRole("switch"));
            expect(location.search).toBe("?show=all");
        },
    );

    it("distinguishes None from a departed player when restoring filters", () => {
        history.replaceState(null, "", props.action + "?player=");
        render(<CampaignGangPicker {...props} />);
        expect(rows()).toHaveLength(0);
        expect(
            screen.getByRole("button", { name: /^Player\s*0$/ }),
        ).toBeTruthy();

        history.replaceState(
            null,
            "",
            props.action + "?q=Ash&player=gone&min=800&max=950&show=all",
        );
        fireEvent.popState(window);
        expect(rows()).toEqual(["Ash Rats"]);
        expect(screen.getByRole("button", { name: "Player" })).toBeTruthy();
        fireEvent.change(screen.getByRole("searchbox"), {
            target: { value: "Rats" },
        });
        expect(location.search).toBe("?q=Rats&min=800&max=950&show=all");
    });

    it("restores the Player menu from history and clears it with Show all gangs", async () => {
        const user = userEvent.setup();
        render(<CampaignGangPicker {...props} />);
        history.replaceState(null, "", props.action + "?player=vex");
        fireEvent.popState(window);
        await user.click(screen.getByRole("button", { name: /^Player\s*1$/ }));
        expect(
            screen.getByRole("checkbox", { name: "vex", checked: true }),
        ).toBeTruthy();
        expect(
            screen.getByRole("checkbox", { name: "kesh", checked: false }),
        ).toBeTruthy();
        await user.click(screen.getByRole("button", { name: "None" }));
        await user.click(screen.getByRole("button", { name: "Apply filters" }));
        await user.click(
            screen.getByRole("button", { name: "Show all gangs" }),
        );
        expect(rows()).toHaveLength(4);
        await user.click(screen.getByRole("button", { name: "Player" }));
        expect(screen.getAllByRole("checkbox", { checked: true })).toHaveLength(
            2,
        );
    });

    it("narrows to the wealth range", async () => {
        const user = userEvent.setup();
        render(<CampaignGangPicker {...props} />);
        await user.click(screen.getByRole("button", { name: /Wealth/ }));
        fireEvent.change(screen.getByRole("slider", { name: "Minimum" }), {
            target: { value: "300" },
        });
        fireEvent.change(screen.getByRole("slider", { name: "Maximum" }), {
            target: { value: "950" },
        });
        expect(rows()).toEqual(["Wild Cats"]);
    });

    it("names each owner with their badge and shows the credits link", () => {
        render(<CampaignGangPicker {...props} />);
        expect(
            screen.getByText(
                /Gangs with unlimited credits automatically use it/,
            ),
        ).toBeTruthy();
        const kings = screen
            .getByRole("link", { name: "Slag Kings" })
            .closest("li")!;
        expect(
            within(kings).getByRole("img", { name: "Guilder supporter" }),
        ).toBeTruthy();
        expect(
            within(kings)
                .getByRole("link", { name: /vex/ })
                .getAttribute("href"),
        ).toBe("/n26/users/@vex/");
        const spirits = screen
            .getByRole("link", { name: "Free Spirits" })
            .closest("li")!;
        expect(within(spirits).getByText(/Unlimited credits/)).toBeTruthy();
        expect(
            within(spirits)
                .getByRole("link", { name: "Review credits budget" })
                .getAttribute("href"),
        ).toBe("/n26/gangs/d/edit/#starting-credits");
    });

    it("rounds the wealth range up to a step so the richest gang can return", async () => {
        const user = userEvent.setup();
        render(
            <CampaignGangPicker
                {...props}
                gangs={[gang("a", "Slag Kings", "vex", 55)]}
                wealthCeiling={55}
            />,
        );
        await user.click(screen.getByRole("button", { name: /Wealth/ }));
        const maximum = screen.getByRole("slider", { name: "Maximum" });
        expect(maximum.getAttribute("max")).toBe("100");
        fireEvent.change(maximum, { target: { value: "50" } });
        expect(rows()).toHaveLength(0);
        fireEvent.change(maximum, { target: { value: "100" } });
        expect(rows()).toEqual(["Slag Kings"]);
        expect(
            screen.getByRole("button", { name: /Wealth/ }).textContent,
        ).toContain("Any");
    });

    it("draws no owner, player filter or wealth range where none applies", () => {
        render(
            <CampaignGangPicker
                {...props}
                gangs={[gang("a", "Slag Kings", "vex", 0, { ownerLink: null })]}
                badges={{}}
                playerOptions={[]}
                wealthCeiling={0}
            />,
        );
        expect(screen.queryByRole("button", { name: /Player/ })).toBeNull();
        expect(screen.queryByRole("button", { name: /Wealth/ })).toBeNull();
        expect(
            within(screen.getByRole("list", { name: "Gangs" })).getAllByRole(
                "link",
            ),
        ).toHaveLength(1);
        expect(screen.getByText(/of 1 gang$/)).toBeTruthy();
    });
});

const joined = {
    ...props,
    requestKey: "second",
    gangs: props.gangs.map((row) =>
        row.pk === "a"
            ? { ...row, playing: true, removeHref: "/gangs/a/remove/" }
            : row,
    ),
};
function saved(picker = joined) {
    return Response.json({
        requestKey: "first",
        picker,
        notice: "Slag Kings joined Ash Gates.",
        warnings: ["Slag Kings is over the budget."],
    });
}

it("drops the Player filter if the updated list has only one owner", async () => {
    history.replaceState(null, "", props.action + "?player=vex");
    const singleOwner = {
        ...joined,
        gangs: joined.gangs.filter((row) => row.owner === "vex"),
        playerOptions: [],
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(saved(singleOwner)));
    render(<CampaignGangPicker {...props} />);
    fireEvent.click(screen.getAllByRole("button", { name: "Add" })[0]);
    await waitFor(() => expect(rows()).toEqual(["Free Spirits"]));
    expect(screen.queryByRole("button", { name: /Player/ })).toBeNull();
    fireEvent.click(screen.getByRole("switch"));
    expect(location.search).toBe("?show=all");
});

it("focuses the next available gang when the new member is hidden", async () => {
    const toasts = captureSuccessToasts();
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValueOnce(
            Response.json({
                requestKey: "first",
                picker: joined,
                notice: "Slag Kings joined Ash Gates.",
                warnings: [],
            }),
        ),
    );
    const user = userEvent.setup();
    render(<CampaignGangPicker {...props} />);
    const [first, next] = screen.getAllByRole("button", { name: "Add" });
    await user.click(first);
    await waitFor(() => expect(document.activeElement).toBe(next));
    expect(toasts).toEqual(["Slag Kings joined Ash Gates."]);
    expect(screen.queryByText(toasts[0])).toBeNull();
    expect(
        screen.getByRole("link", { name: "Remove Slag Kings" }),
    ).toBeTruthy();
});

it("keeps the search and warnings after adding a gang and uses the next key", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(saved())
        .mockResolvedValueOnce(
            Response.json(
                { errors: { gang: ["This gang has left."] } },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<CampaignGangPicker {...props} />);
    await user.type(screen.getByRole("searchbox"), "vex");
    await user.click(screen.getAllByRole("button", { name: "Add" })[0]);
    expect(
        await screen.findByText("Slag Kings is over the budget."),
    ).toBeTruthy();
    expect(toasts).toEqual(["Slag Kings joined Ash Gates."]);
    expect(rows()).toEqual(["Free Spirits"]);
    expect(location.search).toBe("?q=vex");
    expect(
        screen.getByRole("link", { name: "Remove Slag Kings" }),
    ).toBeTruthy();
    expect(Object.fromEntries(fetchMock.mock.calls[0]![1].body)).toMatchObject({
        gang: "a",
        request_key: "first",
        revision: "revision-a",
    });
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByText("This gang has left.")).toBeTruthy();
    const affected = screen.getByRole("button", { name: "Add" });
    expect(toasts).toHaveLength(1);
    expect(affected.getAttribute("aria-invalid")).toBe("true");
    expect(affected.getAttribute("aria-describedby")).toBe(
        screen.getByText("This gang has left.").parentElement?.id,
    );
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    await user.type(screen.getByRole("searchbox"), " another");
    expect(screen.getByText("This gang has left.")).toBeTruthy();
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();

    expect(Object.fromEntries(fetchMock.mock.calls[1]![1].body)).toMatchObject({
        gang: "d",
        request_key: "second",
        revision: "revision-d",
    });
});

it("retries only the original gang after losing the response", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(saved());
    vi.stubGlobal("fetch", fetchMock);
    const view = render(<CampaignGangPicker {...props} />);
    fireEvent.click(screen.getAllByRole("button", { name: "Add" })[0]);
    expect(
        await screen.findByRole("button", { name: "Retry adding Slag Kings" }),
    ).toBeTruthy();
    view.unmount();
    render(<CampaignGangPicker {...joined} />);
    expect(screen.getAllByRole("button", { name: "Add" })[0]).toHaveProperty(
        "disabled",
        true,
    );
    fireEvent.click(
        screen.getByRole("button", { name: "Retry adding Slag Kings" }),
    );
    await waitFor(() =>
        expect(toasts).toEqual(["Slag Kings joined Ash Gates."]),
    );
    expect(fetchMock.mock.calls[0]![1].body.toString()).toBe(
        fetchMock.mock.calls[1]![1].body.toString(),
    );
    expect(sessionStorage.length).toBe(0);
});

it("refreshes a stale list without dropping filters", async () => {
    history.replaceState(null, "", props.action + "?q=vex&min=50");
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { errors: { __all__: ["Already playing."] } },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(Response.json(joined));
    vi.stubGlobal("fetch", fetchMock);
    render(<CampaignGangPicker {...props} />);
    fireEvent.click(screen.getAllByRole("button", { name: "Add" })[0]);
    fireEvent.click(
        await screen.findByRole("button", { name: "Review gangs" }),
    );
    await waitFor(() => expect(rows()).toEqual(["Free Spirits"]));
    expect(screen.getByRole("searchbox")).toHaveProperty("value", "vex");
    expect(location.search).toBe("?q=vex&min=50");
    expect(sessionStorage.length).toBe(0);
});

it("previews losses and returns the removed gang to the filtered picker", async () => {
    const toasts = captureSuccessToasts();
    history.replaceState(null, "", props.action + "?q=slag&show=all");
    const page = {
        title: "Remove Slag Kings?",
        lead: "",
        action: "/gangs/a/remove/",
        csrfToken: "csrf",
        submitLabel: "Remove gang",
        submitVariant: "danger",
        cancelUrl: props.action,
        cancelLabel: "Cancel",
        breadcrumbs: [],
        alerts: [],
        facts: [],
        checkbox: null,
        hidden: [],
        notes: [],
        sections: [],
        empty: "",
        bullets: ["Return the mine"],
        errors: [],
        choice: null,
        command: { viewer: "9", revision: "membership", requestKey: "leaving" },
    };
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(Response.json(page))
        .mockResolvedValueOnce(
            Response.json({
                requestKey: "leaving",
                picker: { ...props, requestKey: "third" },
                notice: "Removed Slag Kings.",
                warnings: [],
            }),
        );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<CampaignGangPicker {...joined} />);
    await user.click(screen.getByRole("link", { name: "Remove" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Return the mine")).toBeTruthy();
    expect(location.search).toContain("remove=a");
    await user.click(
        within(dialog).getByRole("button", { name: "Remove gang" }),
    );
    await waitFor(() => expect(toasts).toEqual(["Removed Slag Kings."]));
    expect(screen.getByRole("button", { name: "Add" })).toBeTruthy();
    await waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: "Add" }),
        ),
    );
    expect(rows()).toEqual(["Slag Kings"]);
    expect(fetchMock.mock.calls[1]![0]).toBe("/gangs/a/remove/?picker=1");
    expect(Object.fromEntries(fetchMock.mock.calls[1]![1].body)).toMatchObject({
        request_key: "leaving",
        revision: "membership",
    });
    await waitFor(() => expect(location.search).toBe("?q=slag&show=all"));
});
