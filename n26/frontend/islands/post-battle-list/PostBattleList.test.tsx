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
    expect(
        screen
            .getByRole("heading", { name: "Start a standalone report" })
            .closest("section")?.className,
    ).toContain("n26-form-section-card");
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
