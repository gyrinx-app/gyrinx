import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { Permission, type PermissionProps } from "./Permission";

const props: PermissionProps = {
    mode: "permission",
    campaign: "Gilden basin",
    gangName: "Watch",
    gangHref: "/watch/",
    ally: "Harbour",
    reason: "Last delegate left",
    granted: false,
    awaitingSettlement: false,
    href: "/watch/alliances/permission/",
    csrfToken: "token",
    requestKey: "request",
    recoveryKey: "judge:watch:permission",
    revision: "agreement",
};
afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    sessionStorage.clear();
});
test("allows a new alliance without choosing an ally or spending credits", async () => {
    const navigate = vi.fn();
    const save = vi.fn(async (href: string, options: RequestInit) => {
        expect(href).toBe(props.href);
        expect(
            Object.fromEntries(new URLSearchParams(String(options.body))),
        ).toEqual({
            revision: "agreement",
            request_key: "request",
            csrfmiddlewaretoken: "token",
        });
        return new Response(
            JSON.stringify({
                outcome: "saved",
                requestKey: "request",
                destination: props.gangHref,
            }),
            { headers: { "Content-Type": "application/json" } },
        );
    });
    vi.stubGlobal("fetch", save);
    render(<Permission {...props} onNavigate={navigate} />);
    expect(screen.getByText("Harbour · Last delegate left")).toBeTruthy();
    expect(screen.getByText(/The owner chooses an ally/)).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(
        screen.getByRole("button", { name: "Allow new alliance" }),
    );
    expect(save).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
});
test("shows that the owner has yet to use the existing permission", () => {
    render(<Permission {...props} granted revision="" />);
    expect(screen.getByText(/already has permission/)).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: "Allow new alliance" }),
    ).toBeNull();
});

test("a sign-in failure can reload without keeping a partial permission draft", async () => {
    const navigate = vi.fn();
    vi.stubGlobal(
        "fetch",
        vi.fn(async () => new Response(null, { status: 401 })),
    );
    render(<Permission {...props} onNavigate={navigate} />);
    await userEvent.click(
        screen.getByRole("button", { name: "Allow new alliance" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Reload form" }),
    );
    expect(
        screen.queryByRole("button", { name: "Allow new alliance" }),
    ).toBeNull();
    expect(navigate).toHaveBeenCalledWith(location.pathname + location.search);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("tells the arbitrator which decision the owner still needs to make", () => {
    render(<Permission {...props} awaitingSettlement revision="" />);
    expect(screen.getByText(/owner must settle the awakening/)).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: "Allow new alliance" }),
    ).toBeNull();
});
