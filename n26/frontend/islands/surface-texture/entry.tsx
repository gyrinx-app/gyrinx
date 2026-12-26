import { createPortal } from "react-dom";
import {
    FighterSeed,
    FighterTexture,
    FooterTexture,
} from "../../pixel-texture";
import { mount as mountRoot } from "../../runtime/mount";

/** Cotton owns the controls. Only the decorative layers belong to React. */
function CardTextures({ card, seed }: { card: HTMLElement; seed: string }) {
    const header = card.querySelector(".n26-model-header");
    const body = card.querySelector(
        ".n26-model-card-body, .n26-card-tabs, .n26-model-card-fallback",
    );
    const tabs = body?.querySelector(
        ".n26-inset-tabs, .n26-card-tabs > div > div:first-of-type",
    );
    const menu = body?.querySelector(".n26-tab-actions details > div");
    return (
        <FighterSeed.Provider value={seed}>
            {header && createPortal(<FighterTexture part="header" />, header)}
            {body && createPortal(<FighterTexture part="body" />, body)}
            {tabs && createPortal(<FighterTexture part="tabs" />, tabs)}
            {menu && createPortal(<FighterTexture part="menu" />, menu)}
        </FighterSeed.Provider>
    );
}

export function mount(element: HTMLElement, seed: string | null) {
    if (seed === null) return mountRoot(element, FooterTexture, {});
    const card = element.closest<HTMLElement>(".n26-model-card")!;
    return mountRoot(element, CardTextures, { card, seed });
}
