import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { FeatureControls } from "./FeatureControls";

it("links controls to the server-rendered cards and tracks swipes", () => {
    render(
        <>
            <div id="cards">
                <section>
                    <h2>Gangs</h2>
                </section>
                <section>
                    <h2>Campaigns</h2>
                </section>
            </div>
            <FeatureControls trackId="cards" />
        </>,
    );
    const track = document.getElementById("cards")!;
    Object.defineProperties(track, {
        scrollWidth: { value: 600 },
        clientWidth: { value: 300 },
    });
    const second = track.children[1]!;
    second.scrollIntoView = vi.fn();
    const next = screen.getByRole("button", { name: "Next card" });
    fireEvent.click(next);
    expect(second.scrollIntoView).toHaveBeenCalled();
    fireEvent.scroll(track, { target: { scrollLeft: 300 } });
    expect(next.hasAttribute("disabled")).toBe(true);
    expect(
        screen
            .getByRole("button", { name: "Campaigns" })
            .getAttribute("aria-current"),
    ).toBe("true");
});
