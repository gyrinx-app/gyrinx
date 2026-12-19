import { captureSuccessToasts } from "../../test/toasts";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CampaignInvitations } from "../../ui/CampaignInvitations";

const row = {
    id: "one",
    name: "Ash Gates",
    href: "/one/",
    answerHref: "/one/answer/",
    owner: null,
    message: "Friday night",
    requestKey: "first",
    revision: "r1",
};
const panel = {
    invitations: [row],
    badges: {},
    csrfToken: "csrf",
    returnHref: "/campaigns/?q=ash",
};
afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

it("declines just the selected invitation on the campaign index", async () => {
    const toasts = captureSuccessToasts();
    const second = {
        ...row,
        id: "two",
        name: "Wastes",
        requestKey: "second",
        revision: "r2",
    };
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValueOnce(
            Response.json({
                requestKey: "first",
                answer: "decline",
                notice: "You declined Ash Gates.",
            }),
        ),
    );
    const navigate = vi.fn();
    render(
        <CampaignInvitations
            {...panel}
            invitations={[row, second]}
            onNavigate={navigate}
        />,
    );
    fireEvent.click(screen.getAllByRole("button", { name: "Decline" })[0]);
    await waitFor(() => expect(toasts).toEqual(["You declined Ash Gates."]));
    expect(screen.queryByRole("link", { name: "Ash Gates" })).toBeNull();
    await waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("link", { name: "Wastes" }),
        ),
    );
    expect(navigate).not.toHaveBeenCalled();
});

it("opens the campaign with the new permissions after replying on its page", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi.fn().mockResolvedValueOnce(
        Response.json({
            requestKey: "first",
            answer: "accept",
            notice: "You joined Ash Gates.",
            nextUrl: "/one/",
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const navigate = vi.fn();
    render(<CampaignInvitations {...panel} campaign onNavigate={navigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/one/"));
    expect(toasts).toHaveLength(0);
    expect(Object.fromEntries(fetchMock.mock.calls[0]![1].body)).toMatchObject({
        answer: "accept",
        revision: "r1",
        surface: "campaign",
    });
});

it("restores only the original answer when its response went missing", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(
            Response.json({
                requestKey: "first",
                answer: "decline",
                notice: "You declined Ash Gates.",
            }),
        );
    vi.stubGlobal("fetch", fetchMock);
    const view = render(<CampaignInvitations {...panel} />);
    fireEvent.click(screen.getByRole("button", { name: "Decline" }));
    expect(
        await screen.findByRole("button", { name: "Retry decline" }),
    ).toBeTruthy();
    view.unmount();
    render(
        <CampaignInvitations
            {...panel}
            invitations={[{ ...row, requestKey: "new" }]}
        />,
    );
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Retry decline" }));
    await waitFor(() => expect(toasts).toEqual(["You declined Ash Gates."]));
    expect(fetchMock.mock.calls[0]![1].body.toString()).toBe(
        fetchMock.mock.calls[1]![1].body.toString(),
    );
    expect(sessionStorage.length).toBe(0);
});

it("requires review before answering a replacement invitation", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValueOnce(
                Response.json(
                    { errors: { __all__: ["This invitation changed."] } },
                    { status: 409 },
                ),
            ),
    );
    const navigate = vi.fn();
    render(<CampaignInvitations {...panel} onNavigate={navigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Decline" }));
    expect(await screen.findByText("This invitation changed.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Review invitations" }));
    expect(navigate).toHaveBeenCalledWith(panel.returnHref);
    expect(sessionStorage.length).toBe(0);
});
