import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { postForm } from "../../http/command";
import { HomeSignup } from "./HomeSignup";

vi.mock("../../http/command", () => ({ postForm: vi.fn() }));
afterEach(() => vi.unstubAllGlobals());

it.each([
    [
        200,
        { available: false },
        "That username is unavailable. Choose another.",
    ],
    [429, {}, "Too many attempts. Try again in two minutes."],
    [200, {}, "We couldn’t check that username. Please try again."],
] as const)(
    "keeps the form editable after a blocked check %s %j",
    async (status, data, message) => {
        vi.stubGlobal("grecaptcha", {
            ready: (run: () => void) => run(),
            execute: async () => "proof",
        });
        vi.mocked(postForm).mockResolvedValueOnce({ status, data });
        render(
            <HomeSignup
                checkUrl="/check/"
                signupUrl="/signup/"
                csrfToken="csrf"
                siteKey="key"
            />,
        );
        const field = screen.getByLabelText("Choose a username");
        fireEvent.change(field, { target: { value: "Ganger" } });
        const button = screen.getByRole("button", { name: "Sign up" });
        fireEvent.click(button);
        expect(button.getAttribute("aria-busy")).toBe("true");
        expect(await screen.findByText(message)).toBeTruthy();
        expect(postForm).toHaveBeenCalledWith(
            "/check/",
            new URLSearchParams({ username: "Ganger", token: "proof" }),
            "csrf",
        );
        expect(button.hasAttribute("disabled")).toBe(false);
        fireEvent.change(field, { target: { value: "Other" } });
        expect(screen.queryByText(message)).toBeNull();
    },
);

it("ignores a challenge that completes after the check times out", async () => {
    vi.useFakeTimers();
    try {
        const execute = vi.fn();
        let finish!: (token: string) => void;
        execute.mockReturnValue(
            new Promise<string>((resolve) => {
                finish = resolve;
            }),
        );
        vi.stubGlobal("grecaptcha", {
            ready: (run: () => void) => run(),
            execute,
        });
        vi.mocked(postForm).mockClear();
        render(
            <HomeSignup
                checkUrl="/check/"
                signupUrl="/signup/"
                csrfToken="csrf"
                siteKey="key"
            />,
        );
        fireEvent.change(screen.getByLabelText("Choose a username"), {
            target: { value: "Ganger" },
        });
        fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
        await act(async () => {
            await vi.advanceTimersByTimeAsync(15000);
        });
        expect(execute).toHaveBeenCalledOnce();
        expect(
            screen.getByText(
                "We couldn’t check that username. Please try again.",
            ),
        ).toBeTruthy();
        await act(async () => {
            finish("late");
        });
        expect(postForm).not.toHaveBeenCalled();
    } finally {
        vi.useRealTimers();
    }
});
