import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { TextureLab } from "./TextureLab";

beforeEach(() => {
    window.history.replaceState(null, "", "/");
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
});

it("carries the texture and its changes into the frames tab", () => {
    render(<TextureLab fighters={[]} />);
    fireEvent.click(screen.getByRole("button", { name: "Rust" }));
    fireEvent.click(screen.getByRole("tab", { name: "Frames and motifs" }));
    expect(
        screen.getByLabelText<HTMLInputElement>("Add the rust texture").checked,
    ).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Edit texture" }));
    screen.getByRole("tab", { name: "Textures", selected: true });
    screen.getByRole("heading", { name: "Edit rust" });
});

it("resets a changed frame to the one chosen in the gallery", () => {
    window.history.replaceState(null, "", "/?tab=frames");
    render(<TextureLab fighters={[]} />);
    fireEvent.click(screen.getByRole("button", { name: "Cog" }));
    const reset = screen.getByRole<HTMLButtonElement>("button", {
        name: "Reset frame",
    });
    expect(reset.disabled).toBe(true);

    const metal = screen.getByLabelText<HTMLSelectElement>("Metal");
    fireEvent.change(metal, { target: { value: "steel" } });
    expect(reset.disabled).toBe(false);
    fireEvent.click(reset);
    expect(metal.value).toBe("brass");
    expect(reset.disabled).toBe(true);
});
