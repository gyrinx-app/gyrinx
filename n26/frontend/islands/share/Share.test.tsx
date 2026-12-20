import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mountHoldingDialogs } from "../../test/holdings";
import cotton from "../../generated/cotton.json";
import { Share, shareNavigation, type ShareProps } from "../../ui/Share";
import { QUERY_CHANGE } from "../../runtime/useQueryHref";

const props: ShareProps = {
    url: "/n26/g/1/",
    message: "Link copied.",
    size: "xs",
    variant: "ghost",
};

function installShare(share: ReturnType<typeof vi.fn> | undefined) {
    Object.defineProperty(navigator, "share", {
        configurable: true,
        value: share,
    });
}

function installCanShare(canShare: ReturnType<typeof vi.fn> | undefined) {
    Object.defineProperty(navigator, "canShare", {
        configurable: true,
        value: canShare,
    });
}

function installClipboard(writeText: ReturnType<typeof vi.fn> | undefined) {
    Object.defineProperty(navigator, "clipboard", {
        configurable: true,
        value: writeText ? { writeText } : undefined,
    });
}

const initialUrl = location.href;

afterEach(() => {
    window.history.replaceState(null, "", initialUrl);
    vi.useRealTimers();
    installShare(undefined);
    installCanShare(undefined);
    installClipboard(undefined);
    vi.restoreAllMocks();
});

function renderShare(initial?: Partial<ShareProps>) {
    render(<Share {...props} {...initial} />);
    return screen.getByRole<HTMLAnchorElement>("link", { name: "Share" });
}

function prevented(link: HTMLElement, init: MouseEventInit = {}) {
    let defaultPrevented = false;
    document.addEventListener(
        "click",
        (event) => {
            defaultPrevented = event.defaultPrevented;
            event.preventDefault();
        },
        { once: true },
    );
    fireEvent.click(link, init);
    return defaultPrevented;
}

describe("Share", () => {
    it("shares updated URL choices after editing scenario controls", () => {
        const share = vi.fn().mockResolvedValue(undefined);
        installShare(share);
        window.history.replaceState(
            null,
            "",
            "/n26/scenario/?crew=2&side_job=escher-3",
        );
        renderShare({
            url: "/n26/scenario/?crew=2&side_job=escher-3",
            queryKeys: ["crew_pick", "side_job_pick", "side_jobs"],
        });
        act(() => {
            window.history.pushState(
                null,
                "",
                "/n26/scenario/?crew=2&side_job=escher-3&crew_pick=leave&side_job_pick=orlock&side_jobs=1",
            );
            window.dispatchEvent(new Event(QUERY_CHANGE));
        });
        fireEvent.click(screen.getByRole("link", { name: "Share" }));
        const url = new URL(share.mock.calls[0][0].url);
        expect(url.searchParams.get("crew_pick")).toBe("leave");
        expect(url.searchParams.get("side_job_pick")).toBe("orlock");
        expect(url.searchParams.get("side_job")).toBe("escher-3");
    });
    it("shares the result URL with its custom label", () => {
        const share = vi.fn().mockResolvedValue(undefined);
        installShare(share);
        const url = "/n26/scenario/?deployment=4&objective=5&side_job=2&crew=1";
        render(<Share {...props} url={url} label="Share result" />);
        const link = screen.getByRole<HTMLAnchorElement>("link", {
            name: "Share result",
        });
        expect(screen.getByText("Share result")).toBeTruthy();
        expect(prevented(link)).toBe(true);
        expect(share).toHaveBeenCalledWith({ url: link.href });
        expect(link.href).toContain(
            "deployment=4&objective=5&side_job=2&crew=1",
        );
    });

    it("draws the extra-small ghost link and hides the word below sm", () => {
        const link = renderShare();
        expect(link.getAttribute("href")).toBe("/n26/g/1/");
        expect(link.className).toContain(cotton.buttons.link.plain.ghost);
        expect(link.className).toContain(cotton.buttons.sizes.xs);
        expect(link.className).toContain(
            "!inline-flex min-h-5 items-center gap-1.5 !py-px",
        );
        expect(link.querySelector("svg")?.getAttribute("class")).toContain(
            "size-3.5",
        );
        expect(screen.getByText("Share").className).toContain("hidden");
        expect(screen.getByText("Share").className).toContain("sm:inline");
        expect(screen.getByRole("status").textContent).toBe("");
    });

    it("opens the share sheet with the link's absolute href", () => {
        const share = vi.fn().mockResolvedValue(undefined);
        const writeText = vi.fn();
        installShare(share);
        installCanShare(vi.fn().mockReturnValue(true));
        installClipboard(writeText);
        const link = renderShare();

        expect(prevented(link)).toBe(true);
        expect(share).toHaveBeenCalledWith({ url: link.href });
        expect(link.href).toMatch(/^https?:\/\//);
        expect(writeText).not.toHaveBeenCalled();
        expect(screen.getByRole("status").textContent).toBe("");
    });

    it("leaves a modified click or a new-window link to the browser", () => {
        const share = vi.fn();
        installShare(share);
        const link = renderShare();

        expect(prevented(link, { metaKey: true })).toBe(false);
        expect(prevented(link, { ctrlKey: true })).toBe(false);
        expect(prevented(link, { shiftKey: true })).toBe(false);
        expect(prevented(link, { altKey: true })).toBe(false);
        expect(prevented(link, { button: 1 })).toBe(false);
        link.target = "_blank";
        expect(prevented(link)).toBe(false);
        expect(share).not.toHaveBeenCalled();
    });

    it("ignores a dismissed share sheet", async () => {
        const share = vi
            .fn()
            .mockRejectedValue(
                Object.assign(new Error("dismissed"), { name: "AbortError" }),
            );
        const writeText = vi.fn();
        installShare(share);
        installClipboard(writeText);
        const link = renderShare();

        fireEvent.click(link);
        await vi.waitFor(() => expect(share).toHaveBeenCalled());
        expect(writeText).not.toHaveBeenCalled();
        expect(screen.getByRole("status").textContent).toBe("");
    });

    it("copies the absolute link when the share sheet fails", async () => {
        const share = vi.fn().mockRejectedValue(new Error("unavailable"));
        const writeText = vi.fn().mockResolvedValue(undefined);
        installShare(share);
        installCanShare(undefined);
        installClipboard(writeText);
        const link = renderShare({
            message: "Link copied. Only people with the link can open it.",
        });

        fireEvent.click(link);
        expect((await screen.findByRole("status")).textContent).toBe(
            "Link copied. Only people with the link can open it.",
        );
        expect(writeText).toHaveBeenCalledWith(link.href);
    });

    it("copies when the browser has no share sheet", async () => {
        const writeText = vi.fn().mockResolvedValue(undefined);
        installShare(undefined);
        installClipboard(writeText);
        const link = renderShare();

        fireEvent.click(link);
        expect((await screen.findByRole("status")).textContent).toBe(
            "Link copied.",
        );
        expect(writeText).toHaveBeenCalledWith(link.href);
    });

    it("copies when the page cannot be shared", async () => {
        const share = vi.fn();
        const writeText = vi.fn().mockResolvedValue(undefined);
        installShare(share);
        installCanShare(vi.fn().mockReturnValue(false));
        installClipboard(writeText);
        const link = renderShare();

        fireEvent.click(link);
        expect(await screen.findByText("Link copied.")).not.toBeNull();
        expect(share).not.toHaveBeenCalled();
        expect(writeText).toHaveBeenCalledWith(link.href);
    });

    it("follows a link to another page when the copy fails", async () => {
        const assign = vi
            .spyOn(shareNavigation, "assign")
            .mockImplementation(() => {});
        const writeText = vi.fn().mockRejectedValue(new Error("denied"));
        installShare(undefined);
        installClipboard(writeText);
        const link = renderShare();

        fireEvent.click(link);
        await vi.waitFor(() => expect(assign).toHaveBeenCalledWith(link.href));
        expect(screen.getByRole("status").textContent).toBe("");
    });

    it("follows a link to another page when the clipboard is missing", () => {
        const assign = vi
            .spyOn(shareNavigation, "assign")
            .mockImplementation(() => {});
        installShare(undefined);
        installClipboard(undefined);
        const link = renderShare();

        fireEvent.click(link);
        expect(assign).toHaveBeenCalledWith(link.href);
    });

    it.each(["missing", "denied", "blocked synchronously"])(
        "keeps the page and selects the link when clipboard access is %s",
        async (reason) => {
            mountHoldingDialogs();
            const assign = vi
                .spyOn(shareNavigation, "assign")
                .mockImplementation(() => {});
            window.history.replaceState(
                null,
                "",
                "/n26/scenario/?crew_pick=2&private=1#details",
            );
            const link = renderShare({
                url: "/n26/scenario/?crew=3#scenario",
                queryKeys: ["crew_pick"],
            });
            if (reason === "denied") {
                installShare(
                    vi.fn().mockRejectedValue(new Error("unavailable")),
                );
                installClipboard(
                    vi.fn().mockRejectedValue(new Error("denied")),
                );
            } else if (reason === "blocked synchronously") {
                installClipboard(
                    vi.fn(() => {
                        throw new Error("blocked");
                    }),
                );
            }
            const current = location.href;
            fireEvent.click(link);
            const input = await screen.findByRole<HTMLTextAreaElement>(
                "textbox",
                {
                    name: "Link",
                },
            );
            expect(input.value).toBe(
                location.origin + "/n26/scenario/?crew=3&crew_pick=2#scenario",
            );
            expect(input.readOnly).toBe(true);
            expect(document.activeElement).toBe(input);
            expect(input.selectionStart).toBe(0);
            expect(input.selectionEnd).toBe(input.value.length);
            expect(screen.getByRole("status").textContent).toBe("");
            expect(assign).not.toHaveBeenCalled();
            fireEvent.click(screen.getByRole("button", { name: "Close" }));
            expect(screen.queryByRole("dialog")).toBeNull();
            expect(document.activeElement).toBe(link);
            expect(location.href).toBe(current);
        },
    );

    it("follows another origin even when the path matches", () => {
        const assign = vi
            .spyOn(shareNavigation, "assign")
            .mockImplementation(() => {});
        const link = renderShare({
            url: "https://example.org" + location.pathname,
        });
        fireEvent.click(link);
        expect(assign).toHaveBeenCalledWith(link.href);
        expect(screen.queryByRole("dialog")).toBeNull();
    });

    it("clears the previous copy result and uses the latest link on retry", async () => {
        mountHoldingDialogs();
        const writeText = vi
            .fn()
            .mockResolvedValueOnce(undefined)
            .mockRejectedValueOnce(new Error("denied"))
            .mockResolvedValueOnce(undefined);
        installClipboard(writeText);
        const link = renderShare({
            url: location.pathname,
            queryKeys: ["crew"],
        });
        fireEvent.click(link);
        await screen.findByText("Link copied.");
        act(() => {
            window.history.replaceState(null, "", "?crew=4");
            window.dispatchEvent(new Event(QUERY_CHANGE));
        });
        fireEvent.click(link);
        const dialog = await screen.findByRole("dialog");
        expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe(
            link.href,
        );
        expect(screen.getByRole("status").textContent).toBe("");
        fireEvent(dialog, new Event("cancel", { cancelable: true }));
        expect(document.activeElement).toBe(link);
        fireEvent.click(link);
        await screen.findByText("Link copied.");
        expect(screen.queryByRole("dialog")).toBeNull();
    });

    it("ignores a late denial from a previous attempt", async () => {
        let reject!: (error: Error) => void;
        const first = new Promise<void>((_, fail) => {
            reject = fail;
        });
        installClipboard(
            vi.fn().mockReturnValueOnce(first).mockResolvedValueOnce(undefined),
        );
        const link = renderShare({ url: location.pathname });
        fireEvent.click(link);
        fireEvent.click(link);
        await screen.findByText("Link copied.");
        await act(async () => reject(new Error("late refusal")));
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(screen.getByRole("status").textContent).toBe("Link copied.");
    });

    it("hides the copied message after four seconds, reset by another copy", async () => {
        vi.useFakeTimers();
        const writeText = vi.fn().mockResolvedValue(undefined);
        installShare(undefined);
        installClipboard(writeText);
        const link = renderShare();

        await act(async () => {
            fireEvent.click(link);
        });
        expect(screen.getByRole("status").textContent).toBe("Link copied.");

        act(() => {
            vi.advanceTimersByTime(3999);
        });
        expect(screen.getByRole("status").textContent).toBe("Link copied.");
        await act(async () => {
            fireEvent.click(link);
        });
        act(() => {
            vi.advanceTimersByTime(3999);
        });
        expect(screen.getByRole("status").textContent).toBe("Link copied.");
        act(() => {
            vi.advanceTimersByTime(1);
        });
        expect(screen.getByRole("status").textContent).toBe("");
    });
});
