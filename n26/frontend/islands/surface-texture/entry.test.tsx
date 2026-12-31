import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
    FighterSeed,
    FighterTexture,
    PixelTexture,
    plain,
} from "../../pixel-texture";
import { ModelCard, ModelPreview } from "../../ui";
import { card } from "../../test/modelCard";
import { mount } from "./entry";

beforeEach(() => {
    vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(180);
    vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(76);
});
afterEach(() => vi.restoreAllMocks());

function layers(root: Element) {
    return Array.from(
        root.querySelectorAll(".n26-texture"),
        (el) => el.outerHTML,
    );
}

it("keeps wear across a rename and changes it for a different fighter", () => {
    const view = (id: string, name: string, plain = false) => (
        <ModelCard
            card={{ ...card, name, stored: { ...card.stored, id } }}
            plain={plain}
            frozen
            csrfToken=""
        />
    );
    const { container, rerender } = render(view("one", "Vex"));
    const first = layers(container);
    expect(first).toHaveLength(2);
    rerender(view("one", "Vera"));
    expect(layers(container)).toEqual(first);
    rerender(view("two", "Vera"));
    expect(layers(container)).not.toEqual(first);
    rerender(view("two", "Vera", true));
    expect(layers(container)).toEqual([]);
});

it("matches the React hire preview at the same size and releases Cotton layers", () => {
    const { container } = render(<ModelPreview {...card} />);
    const expected = layers(container);
    expect(expected).toHaveLength(2);
    const host = document.createElement("div");
    host.className = "n26-model-card";
    host.innerHTML =
        '<div class="n26-model-header"><div class="contents"></div></div><div class="n26-model-card-body"></div>';
    let dispose: () => void;
    act(() => {
        dispose = mount(
            host.querySelector<HTMLElement>(".contents")!,
            card.profileName,
        );
    });
    expect(layers(host)).toEqual(expected);
    act(() => dispose());
    expect(layers(host)).toEqual([]);
});

it("keeps the footer pattern fixed and matches the card body for the same seed", () => {
    function footer() {
        const host = document.createElement("div");
        let dispose: () => void;
        act(() => {
            dispose = mount(host, null);
        });
        const result = layers(host);
        act(() => dispose());
        return result;
    }
    const pattern = footer();
    expect(pattern).toHaveLength(1);
    expect(footer()).toEqual(pattern);
    const { container } = render(
        <ModelCard
            card={{ ...card, stored: { ...card.stored, id: "site-footer" } }}
            frozen
            csrfToken=""
        />,
    );
    expect(pattern).toEqual(
        layers(container.querySelector(".n26-model-card-body")!),
    );
});

it("leaves the segmented Cotton tab strip plain", () => {
    const host = document.createElement("div");
    host.className = "n26-model-card";
    host.innerHTML =
        '<div class="n26-model-header"><div class="contents"></div></div>' +
        '<div class="n26-card-tabs"><div><noscript></noscript><div>Card</div><div>Stats</div></div></div>';
    let dispose: () => void;
    act(() => {
        dispose = mount(host.querySelector<HTMLElement>(".contents")!, "one");
    });
    expect(layers(host)).toHaveLength(2);
    expect(layers(host.querySelector(".n26-card-tabs > div")!)).toEqual([]);
    act(() => dispose());
});

it.each(["body", "menu"] as const)(
    "keeps the %s mottled without dark chips or bright flecks",
    (part) => {
        const { container } = render(
            <FighterSeed.Provider value="Vesna">
                <FighterTexture part={part} />
            </FighterSeed.Provider>,
        );
        expect(container.querySelector('[data-ink="shade"]')).not.toBeNull();
        expect(
            container.querySelector('[data-ink="deep"], [data-ink="light"]'),
        ).toBeNull();
    },
);

it("uses lighter wear without chips on the card body", () => {
    const { container } = render(<ModelCard card={card} frozen csrfToken="" />);
    const expected = render(
        <PixelTexture
            seed={card.stored.id}
            recipe={{
                ...plain,
                strength: 0.7,
                contrast: 0.6,
                scale: 13,
                mottle: 0.5,
                brushed: 0.2,
                stains: 0.3,
                fade: "bottom",
                fadeLength: 0.7,
            }}
        />,
    );
    expect(layers(container.querySelector(".n26-model-card-body")!)).toEqual(
        layers(expected.container),
    );
});
