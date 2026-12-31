import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Settlement, type SettlementProps } from "./Settlement";

const navigate = vi.fn();
const props: SettlementProps = {
    mode: "settle",
    gangName: "Watch",
    gangHref: "/watch/",
    ally: "Psi-Syndica",
    name: "Anya",
    power: "Lumen",
    value: 100,
    credits: 350,
    canPay: true,
    href: "/watch/alliances/settle/",
    csrfToken: "token",
    requestKey: "request",
    recoveryKey: "awakening:watch",
    revision: "agreement",
    onNavigate: navigate,
};
const save = vi.fn(async () => {
    return new Response(
        JSON.stringify({
            outcome: "saved",
            requestKey: "request",
            destination: props.gangHref,
        }),
        { headers: { "Content-Type": "application/json" } },
    );
});
const submitted: URLSearchParams[] = [];
const button = (name: string) => screen.getByRole("button", { name });
beforeEach(() => {
    submitted.length = 0;
    navigate.mockClear();
    vi.stubGlobal(
        "fetch",
        vi.fn(async (href: string, options: RequestInit) => {
            expect([props.href, props.href + "?recover=1"]).toContain(href);
            submitted.push(new URLSearchParams(String(options.body)));
            return save();
        }),
    );
});
afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    sessionStorage.clear();
});
test("reviews the balance before paying to keep an awakened fighter", async () => {
    render(<Settlement {...props} />);
    expect(screen.getByText("Psi-Syndica · Lumen")).toBeTruthy();
    expect(button("Confirm choice").hasAttribute("disabled")).toBe(true);
    expect(
        screen.getByRole("link", { name: "Decide later" }).getAttribute("href"),
    ).toBe(props.gangHref);
    await userEvent.click(
        screen.getByRole("radio", { name: /Keep Anya for 100¢/ }),
    );
    expect(screen.getByText("After payment you’ll have 250¢.")).toBeTruthy();
    expect(submitted).toHaveLength(0);
    await userEvent.click(button("Pay 100¢"));
    expect(Object.fromEntries(submitted[0])).toEqual({
        revision: "agreement",
        request_key: "request",
        decision: "pay",
        csrfmiddlewaretoken: "token",
    });
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
});
test("an unaffordable debt never selects release for the owner", async () => {
    render(<Settlement {...props} credits={30} canPay={false} />);
    expect(
        screen
            .getByRole("radio", { name: /Keep Anya/ })
            .hasAttribute("disabled"),
    ).toBe(true);
    expect(button("Confirm choice").hasAttribute("disabled")).toBe(true);
    await userEvent.click(screen.getByRole("radio", { name: /Release Anya/ }));
    expect(
        screen.getByText("Anya will leave the gang with their equipment."),
    ).toBeTruthy();
    expect(submitted).toHaveLength(0);
    await userEvent.click(button("Release fighter"));
    expect(submitted[0].get("decision")).toBe("release");
});
test("retries the same payment after a lost response", async () => {
    save.mockRejectedValueOnce(new Error("response lost"));
    const original = render(<Settlement {...props} />);
    await userEvent.click(screen.getByRole("radio", { name: /Keep Anya/ }));
    await userEvent.click(button("Pay 100¢"));
    expect(await screen.findByText("Pay 100¢ to keep Anya")).toBeTruthy();
    original.unmount();
    render(<Settlement {...props} requestKey="other" />);
    await userEvent.click(button("Retry save"));
    expect(vi.mocked(fetch).mock.calls.at(-1)?.[0]).toBe(
        props.href + "?recover=1",
    );
    expect(submitted[1].toString()).toBe(submitted[0].toString());
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
});
