import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { fromLink, newLab, toLink } from "./lab";
import { TextureLab } from "./TextureLab";

beforeEach(() => {
    window.history.replaceState(null, "", "/");
    localStorage.clear();
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
});

const press = (name: string) =>
    fireEvent.click(screen.getByRole("button", { name }));
const link = () =>
    screen.getByLabelText<HTMLInputElement>("Shareable link").value;
const choice = (label: string) =>
    screen.getByLabelText<HTMLSelectElement>(label);
function saveAs(name: string) {
    // Both tabs have this field. Only the open one is reachable by its role.
    fireEvent.change(
        screen.getByRole("textbox", { name: "Save as a new preset" }),
        { target: { value: name } },
    );
    press("Save preset");
}

it("makes a texture from scratch, uses it in a frame and shares both", () => {
    const { unmount } = render(<TextureLab fighters={[]} />);
    press("New texture");
    fireEvent.change(choice("Ink"), { target: { value: "rust" } });
    fireEvent.change(choice("Card header"), { target: { value: "" } });
    saveAs("Sump");
    expect(choice("Card header").value).toBe("Sump");

    fireEvent.click(screen.getByRole("tab", { name: "Frames and motifs" }));
    press("Cog");
    fireEvent.change(choice("Texture"), { target: { value: "Sump" } });
    saveAs("Sump cog");
    const shared = link();
    unmount();

    // Someone else opens the link, with nothing stored in their browser.
    localStorage.clear();
    window.history.replaceState(null, "", shared);
    render(<TextureLab fighters={[]} />);
    screen.getByRole("heading", { name: "Edit Sump cog" });
    expect(choice("Texture").value).toBe("Sump");
    expect(link()).toBe(shared);
    expect(fromLink(shared)!.textures[0].value.recipe.ink).toBe("rust");
});

it("offers back a deleted preset", () => {
    render(<TextureLab fighters={[]} />);
    saveAs("Mine");
    press("Delete preset");
    expect(screen.queryByRole("button", { name: "Mine" })).toBeNull();
    press("Undo");
    screen.getByRole("button", { name: "Mine" });
});

it("remembers presets in this browser and keeps them when a link opens", () => {
    vi.useFakeTimers();
    const { unmount } = render(<TextureLab fighters={[]} />);
    saveAs("Mine");
    act(() => vi.advanceTimersByTime(400));
    vi.useRealTimers();
    expect(window.location.hash.slice(1)).toBe(link().split("#")[1]);
    unmount();

    window.history.replaceState(null, "", `/#${toLink(newLab)}`);
    render(<TextureLab fighters={[]} address="https://example.com/lab" />);
    screen.getByRole("button", { name: "Mine" });
    expect(link()).toMatch(/^https:\/\/example\.com\/lab#lab1-/);
});

it("opens a link pasted into the field", () => {
    render(<TextureLab fighters={[]} />);
    const pasted = toLink({ ...newLab, seed: "Nyx" });
    fireEvent.change(screen.getByLabelText("Shareable link"), {
        target: { value: `https://example.com/lab#${pasted}` },
    });
    expect(screen.getByLabelText<HTMLInputElement>("Seed").value).toBe("Nyx");
});
