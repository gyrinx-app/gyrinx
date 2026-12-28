import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { PostBattleList, type PostBattleListProps } from "./PostBattleList";

const editor = "/n26/reports/stand-off/edit/";
const props: PostBattleListProps = {
    gangName: "The Ashen Choir",
    csrfToken: "csrf",
    breadcrumbs: [
        { label: "The Ashen Choir", href: "/n26/gangs/choir/" },
        { label: "Post-battle" },
    ],
    campaign: {
        id: "campaign-battles",
        title: "Campaign battles",
        empty: "",
        entries: [
            {
                title: "Stand-off",
                titleHref: "/n26/campaigns/dust/battles/stand-off/",
                meta: "Dust Falls · 20 September 2026",
                saved: "",
                unavailable: "",
                href: "",
                label: "Record results",
                startUrl: "/n26/campaigns/dust/battles/stand-off/report/choir/",
                requestKey: "46ebdbaa-4618-45b6-8d27-e25ca7c2b200",
                primary: true,
            },
        ],
        pages: null,
    },
    standalone: {
        id: "standalone-reports",
        title: "Standalone reports",
        intro: "For battles that are not recorded in a Gyrinx campaign.",
        empty: "No standalone reports yet.",
        reports: [],
        pages: null,
    },
    start: {
        action: "/n26/gangs/choir/post-battle/",
        csrfToken: "csrf",
        recoveryKey: "post-battle-list:player:choir",
        requestKey: "8d1c2b44-7e3a-4f1d-9c20-6b5a0e1f2d33",
        date: "2026-09-20",
        reference: "",
        errors: [],
        dateErrors: [],
        referenceErrors: [],
    },
};

const json = (data: unknown, status = 200) => ({
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

test("starts a standalone report with the date, reference and request key", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(json({ outcome: "saved", nextUrl: editor }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<PostBattleList {...props} onNavigate={navigate} />);
    const card = screen
        .getByRole("heading", { name: "Start a standalone report" })
        .closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    const startDraft = screen.getByRole("button", { name: "Start draft" });
    expect(card?.contains(startDraft)).toBe(false);
    expect(startDraft.closest("form")?.className).toContain("space-y-8");
    expect(startDraft.parentElement?.parentElement?.className).toContain(
        "border-t",
    );
    const user = userEvent.setup();
    await user.type(
        screen.getByRole("textbox", { name: "Reference" }),
        "Stand-off",
    );
    await user.click(screen.getByRole("button", { name: "Start draft" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(editor));
    const body = fetch.mock.calls[0][1].body;
    expect(body.get("date")).toBe("2026-09-20");
    expect(body.get("reference")).toBe("Stand-off");
    expect(body.get("request_key")).toBe(props.start.requestKey);
    expect(fetch.mock.calls[0][1].headers["X-CSRFToken"]).toBe("csrf");
});

test("records a campaign battle with its request key", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(json({ outcome: "saved", nextUrl: editor }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<PostBattleList {...props} onNavigate={navigate} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Record results" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(editor));
    const call = fetch.mock.calls[0];
    expect(call[0]).toBe(props.campaign.entries[0].startUrl);
    expect(call[1].body.get("request_key")).toBe(
        props.campaign.entries[0].requestKey,
    );
    expect(call[1].headers["X-CSRFToken"]).toBe("csrf");
});

test("reloads a restored list after recording results", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(json({ outcome: "saved", nextUrl: editor }));
    vi.stubGlobal("fetch", fetch);
    const reload = vi.fn();
    render(
        <PostBattleList {...props} onNavigate={vi.fn()} onReload={reload} />,
    );
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    expect(reload).not.toHaveBeenCalled();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Record results" }));
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    expect(reload).toHaveBeenCalledTimes(1);
});

test("keeps a refused date beside the field", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                json({ errors: { date: ["Enter a date."] } }, 422),
            ),
    );
    render(<PostBattleList {...props} onNavigate={vi.fn()} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Start draft" }));
    expect(await screen.findByText("Enter a date.")).toBeTruthy();
    expect((screen.getByLabelText("Date") as HTMLInputElement).value).toBe(
        "2026-09-20",
    );
});

test("keeps report links out of the shared busy handler", () => {
    render(<PostBattleList {...props} />);
    expect(
        document.getElementById("campaign-battles")?.getAttribute("data-busy"),
    ).toBe("off");
    expect(
        document
            .getElementById("standalone-reports")
            ?.getAttribute("data-busy"),
    ).toBe("off");
});

test("does not start a draft while recording results", async () => {
    let finish: (value: unknown) => void = () => {};
    const fetch = vi.fn().mockReturnValue(
        new Promise((resolve) => {
            finish = resolve;
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(<PostBattleList {...props} onNavigate={vi.fn()} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Record results" }));
    const start = screen.getByRole<HTMLButtonElement>("button", {
        name: "Start draft",
    });
    expect(start.disabled).toBe(true);
    await user.click(start);
    expect(fetch).toHaveBeenCalledTimes(1);
    finish(json({ outcome: "saved", nextUrl: editor }));
});

test("retries only the unconfirmed campaign start", async () => {
    const other = {
        ...props.campaign.entries[0],
        title: "Ambush",
        startUrl: "/n26/campaigns/dust/battles/ambush/report/choir/",
        requestKey: "aaaaaaaa-4618-45b6-8d27-e25ca7c2b200",
    };
    const fetch = vi.fn().mockResolvedValue({
        status: 500,
        headers: new Headers({ "content-type": "text/plain" }),
        json: async () => ({}),
    });
    vi.stubGlobal("fetch", fetch);
    render(
        <PostBattleList
            {...props}
            campaign={{
                ...props.campaign,
                entries: [props.campaign.entries[0], other],
            }}
            onNavigate={vi.fn()}
        />,
    );
    const user = userEvent.setup();
    const [first, second] = screen.getAllByRole<HTMLButtonElement>("button", {
        name: "Record results",
    });
    await user.click(first);
    expect(await screen.findByText(/Retry this save to check/)).toBeTruthy();
    expect(first.disabled).toBe(false);
    expect(second.disabled).toBe(true);
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Start draft" })
            .disabled,
    ).toBe(true);
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    await user.click(second);
    await user.click(screen.getByRole("button", { name: "Start draft" }));
    expect(fetch).toHaveBeenCalledTimes(1);
    await user.click(first);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(fetch.mock.calls[0][0]).toBe(props.campaign.entries[0].startUrl);
    expect(fetch.mock.calls[1][0]).toBe(fetch.mock.calls[0][0]);
    expect(fetch.mock.calls[0][1].body.get("request_key")).toBe(
        props.campaign.entries[0].requestKey,
    );
    expect(fetch.mock.calls[1][1].body.get("request_key")).toBe(
        props.campaign.entries[0].requestKey,
    );
});

test("a refused campaign start can be left for another report", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                json({ errors: { __all__: ["This battle is closed."] } }, 422),
            ),
    );
    render(<PostBattleList {...props} onNavigate={vi.fn()} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Record results" }));
    expect(await screen.findByText("This battle is closed.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Start draft" })
            .disabled,
    ).toBe(false);
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(false);
});

test("retries an unconfirmed standalone save", async () => {
    const fetch = vi.fn().mockResolvedValue({
        status: 500,
        headers: new Headers({ "content-type": "text/plain" }),
        json: async () => ({}),
    });
    vi.stubGlobal("fetch", fetch);
    render(<PostBattleList {...props} onNavigate={vi.fn()} />);
    const user = userEvent.setup();
    const start = screen.getByRole<HTMLButtonElement>("button", {
        name: "Start draft",
    });
    await user.click(start);
    expect(await screen.findByText(/Retry this save/)).toBeTruthy();
    expect(start.disabled).toBe(false);
    expect((screen.getByLabelText("Date") as HTMLInputElement).disabled).toBe(
        true,
    );
    await user.click(start);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(fetch.mock.calls[0][1].body.toString()).toBe(
        fetch.mock.calls[1][1].body.toString(),
    );
});
