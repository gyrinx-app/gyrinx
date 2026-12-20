import { act, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import type { GalleryCodeProps } from "./GalleryCode";
import { mount } from "./entry";

function example(open = false, label?: "React" | "Cotton") {
    const user = userEvent.setup();
    const host = document.createElement("div");
    const panel = document.createElement("div");
    panel.id = "variants-source";
    panel.hidden = !open;
    const code = document.createElement("code");
    code.className = "highlight";
    panel.append(code);
    const canvas = document.createElement("div");
    canvas.className = "demo-canvas";
    document.body.append(host, canvas, panel);
    const props: GalleryCodeProps = {
        title: "Variants",
        panelId: panel.id,
        alternate: label && {
            label,
            href: "/example/",
            sourceHref: "/example/?source=variants",
        },
    };
    act(() => {
        dispose = mount(host, props);
    });
    return { user, panel, code, canvas };
}

let dispose: () => void;
afterEach(() => {
    act(() => dispose());
    document.body.replaceChildren();
    vi.useRealTimers();
    vi.restoreAllMocks();
});

it("keeps placeholder submissions inside the example without intercepting the icon search or the busy demo", () => {
    const { canvas } = example();
    const form = document.createElement("form");
    canvas.append(form);
    expect(fireEvent.submit(form)).toBe(false);
    form.setAttribute("action", "#");
    expect(fireEvent.submit(form)).toBe(false);
    const submitter = document.createElement("button");
    submitter.setAttribute("formaction", "/n26/design/c/icon/");
    expect(
        form.dispatchEvent(
            new SubmitEvent("submit", {
                bubbles: true,
                cancelable: true,
                submitter,
            }),
        ),
    ).toBe(true);
    form.method = "dialog";
    expect(fireEvent.submit(form)).toBe(true);
    form.method = "get";
    form.setAttribute("action", "");
    expect(fireEvent.submit(form)).toBe(true);
    form.setAttribute("action", "/n26/design/c/icon/");
    expect(fireEvent.submit(form)).toBe(true);
    document.body.append(form);
    form.removeAttribute("action");
    expect(fireEvent.submit(form)).toBe(true);
});

it.each(["React", "Cotton"] as const)(
    "keeps the code panel state when switching to %s",
    async (label) => {
        const open = label === "Cotton";
        const { user, panel } = example(open, label);
        const nav = screen.getByRole("navigation", {
            name: "Variants implementation",
        });
        expect(nav.textContent).toBe("ReactCotton");
        expect(nav.querySelector('[aria-current="page"]')?.textContent).toBe(
            open ? "React" : "Cotton",
        );
        const link = screen.getByRole("link", { name: label });
        const toggle = screen.getByRole("button", {
            name: open ? "Hide code" : "Code",
            expanded: open,
        });
        expect(toggle.getAttribute("aria-controls")).toBe(panel.id);
        expect(link.getAttribute("href")).toBe(
            open ? "/example/?source=variants" : "/example/",
        );
        toggle.focus();
        await user.keyboard("{Enter}");
        expect(panel.hidden).toBe(open);
        expect(
            screen.getByRole("button", {
                name: open ? "Code" : "Hide code",
                expanded: !open,
            }),
        ).toBe(toggle);
        expect(link.getAttribute("href")).toBe(
            open ? "/example/" : "/example/?source=variants",
        );
    },
);

it("copies the current highlighted text and waits for success before announcing it", async () => {
    const { code, panel } = example();
    expect(screen.queryByRole("navigation")).toBeNull();
    const token = document.createElement("span");
    token.textContent = "  <Button>";
    code.append(token, "Save</Button>\n");
    vi.useFakeTimers();
    let finish: () => void;
    const write = vi.spyOn(navigator.clipboard, "writeText").mockImplementation(
        () =>
            new Promise<void>((resolve) => {
                finish = resolve;
            }),
    );
    const copy = screen.getByRole("button", { name: "Copy" });
    fireEvent.click(copy);
    fireEvent.click(copy);
    expect(write).toHaveBeenCalledExactlyOnceWith("<Button>Save</Button>");
    expect(copy.textContent).toBe("Copy");
    expect(screen.getByRole("status").textContent).toBe("");
    await act(async () => finish());
    expect(copy.textContent).toBe("Copied");
    expect(screen.getByRole("status").textContent).toBe("Code copied.");
    act(() => {
        vi.advanceTimersByTime(2000);
    });
    expect(copy.textContent).toBe("Copy");
    expect(panel.hidden).toBe(true);
    expect(panel.querySelector("code span")).toBe(token);
});

it("shows the original code for manual copying when clipboard access fails", async () => {
    const { user, panel, code } = example();
    code.textContent = "<Button>Save</Button>";
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(
        new Error("Denied"),
    );
    await user.click(screen.getByRole("button", { name: "Copy" }));
    expect(screen.getByRole("alert").textContent).toContain("Select the code");
    expect(screen.queryByText("Copied")).toBeNull();
    expect(panel.hidden).toBe(false);
    expect(panel.querySelector("code")).toBe(code);
    await user.click(screen.getByRole("button", { name: "Hide code" }));
    expect(screen.queryByRole("alert")).toBeNull();
});
