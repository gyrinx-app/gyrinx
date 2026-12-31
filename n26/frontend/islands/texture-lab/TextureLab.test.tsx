import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { fromLink, newLab, toLink } from "./lab";
import { unpackTexture } from "./settings";
import { TextureLab } from "./TextureLab";

beforeEach(() => {
    window.history.replaceState(null, "", `/#${toLink(newLab)}`);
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
const shown = (text: string) =>
    within(screen.getByRole("tabpanel")).getByText(text);
// Every tab has these fields. Only those on the open tab have a role.
const choice = (name: string) =>
    screen.getByRole<HTMLSelectElement>("combobox", { name });
const choose = (name: string, value: string) =>
    fireEvent.change(choice(name), { target: { value } });
const tab = (name: string) =>
    fireEvent.click(screen.getByRole("tab", { name }));
function saveAs(name: string) {
    fireEvent.change(
        screen.getByRole("textbox", { name: /^(Name this|Save as another)/ }),
        { target: { value: name } },
    );
    press("Save preset");
}

it("makes a preset of each kind, uses them in the library and shares it all", () => {
    const { unmount } = render(<TextureLab fighters={[]} />);
    press("Start from scratch");
    choose("Ink", "rust");
    shown("Not saved yet");
    saveAs("Sump");
    shown("Saved preset");

    tab("Edges");
    press("Burnt");
    saveAs("Sump edge");

    tab("Frames and motifs");
    press("Cog");
    choose("Texture", "Sump");
    saveAs("Sump cog");

    tab("UI library");
    choose("Card body texture", "Sump");
    choose("Card body edge", "Sump edge");
    choose("Panel frame", "Sump cog");
    expect(choice("Panel texture").disabled).toBe(true);
    const shared = link();
    unmount();

    // Someone else opens the link, with nothing stored in their browser.
    localStorage.clear();
    window.history.replaceState(null, "", shared);
    render(<TextureLab fighters={[]} />);
    expect(choice("Card body texture").value).toBe("Sump");
    expect(choice("Card body edge").value).toBe("Sump edge");
    expect(choice("Panel frame").value).toBe("Sump cog");
    expect(link()).toBe(shared);
    expect(fromLink(shared)!.presets.texture[0].value.recipe.ink).toBe("rust");
});

it("says when the library shows an older version of a preset", () => {
    render(<TextureLab fighters={[]} />);
    saveAs("Mine");
    tab("UI library");
    choose("Card body texture", "Mine");
    tab("Textures");
    choose("Ink", "rust");
    shown("Unsaved changes");

    tab("UI library");
    screen.getByText(/^Mine has unsaved changes/);
    press("Go to texture");
    press("Update preset");
    tab("UI library");
    expect(screen.queryByText(/has unsaved changes/)).toBeNull();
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
    expect(link()).toMatch(/^https:\/\/example\.com\/lab#lab2-/);
});

it("opens a link pasted into the field", () => {
    render(<TextureLab fighters={[]} />);
    const pasted = toLink({ ...newLab, seed: "Nyx" });
    fireEvent.change(screen.getByLabelText("Shareable link"), {
        target: { value: `https://example.com/lab#${pasted}` },
    });
    expect(screen.getByLabelText<HTMLInputElement>("Seed").value).toBe("Nyx");
});

it("adjusts one use of a texture and resets it without editing the preset", () => {
    window.history.replaceState(null, "", "/");
    render(<TextureLab fighters={[]} />);
    const original = link();
    const library = within(screen.getByTestId("library"));
    const button = library.getByRole("button", { name: "Edit gang" });
    const ink = button.querySelector<HTMLElement>(".n26-texture")!;
    const contrast = () => ink.style.getPropertyValue("--n26-texture-contrast");
    const toggle = screen.getByLabelText("Adjust texture for default button");
    fireEvent.click(toggle);
    const slider = screen.getByRole("slider", {
        name: "Default button contrast",
    });
    expect(contrast()).toBe("0.7");
    fireEvent.change(slider, { target: { value: "2" } });
    expect(contrast()).toBe("2");
    const lab = fromLink(link())!;
    expect(lab.library.secondary.adjustments).toEqual({ contrast: 2 });
    expect(lab.library.body.adjustments).toBeUndefined();
    expect(lab.presets).toEqual(fromLink(original)!.presets);
    const adjusted = link();
    press("Clear all");
    expect(button.querySelector(".n26-texture")).toBeNull();
    press("Undo");
    expect(link()).toBe(adjusted);
    fireEvent.click(screen.getByLabelText("Adjust texture for default button"));
    press("Reset to preset for default button");
    expect(link()).toBe(original);
    choose("Default button texture", "none");
    expect(
        screen.queryByLabelText("Adjust texture for default button"),
    ).toBeNull();
});

it("opens with the agreed presets when there is no link", () => {
    window.history.replaceState(null, "", "/");
    render(<TextureLab fighters={[]} />);
    expect(choice("Card header texture").value).toBe("Hazard 1 (Blue)");
    tab("Textures");
    screen.getByRole("button", { name: "Louis 2" });
});

it("loads the app card settings without changing other samples or saved work", () => {
    window.history.replaceState(null, "", "/");
    render(<TextureLab fighters={[]} />);
    fireEvent.click(screen.getByLabelText("Adjust texture for card header"));
    const strength = screen.getByRole("slider", {
        name: "Card header strength",
    });
    fireEvent.change(strength, { target: { value: "1.5" } });
    const before = link();
    press("Use app card textures");
    const after = fromLink(link())!;
    const original = fromLink(before)!;
    expect(after.library).toEqual({
        ...original.library,
        header: { texture: "gyrinx-card-header", edge: "none", frame: "none" },
        body: {
            texture: "gyrinx-card-body-and-footer",
            edge: "none",
            frame: "none",
        },
    });
    expect(after.presets).toEqual(original.presets);
    expect(after.drafts).toEqual(original.drafts);
    press("Undo");
    expect(link()).toBe(before);
});

it("lets a saved lab edit and share copies of the app textures", () => {
    window.history.replaceState(null, "", "/");
    localStorage.setItem("n26-texture-lab", toLink(newLab));
    render(<TextureLab fighters={[]} />);
    press("Gyrinx card menu");
    expect(fromLink(link())!.drafts.texture.value.recipe).toMatchObject({
        strength: 1.2,
        chips: 0,
        grain: 0,
    });
    press("Gyrinx card header");
    // The saved “card header 2” recipe from the lab share link.
    expect(fromLink(link())!.drafts.texture.value.recipe).toEqual(
        unpackTexture("18c30t505805e2sf08g2il03m01"),
    );
    press("Gyrinx card body and footer");
    const strength = screen.getByRole<HTMLInputElement>("slider", {
        name: "Strength",
    });
    expect(strength.value).toBe("0.7");
    fireEvent.change(strength, { target: { value: "0.5" } });
    saveAs("Lighter");
    expect(fromLink(link())!.presets.texture[0].value.recipe.strength).toBe(
        0.5,
    );
    press("Gyrinx card body and footer");
    expect(fromLink(link())!.drafts.texture.value.recipe.strength).toBe(0.7);
});
