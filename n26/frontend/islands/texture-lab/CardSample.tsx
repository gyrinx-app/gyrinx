import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { SheetMember, type Member } from "../../ui";
import { PixelTexture } from "../../pixel-texture";
import type { SampleTexture } from "./lab";
import { isShaped } from "./settings";

/** Marks one section of the live card as a texture host while it has one. */
function useHost(
    holder: React.RefObject<HTMLDivElement | null>,
    selector: string,
    texture: SampleTexture | undefined,
) {
    const [host, setHost] = useState<HTMLElement | null>(null);
    useLayoutEffect(() => {
        setHost(holder.current!.querySelector<HTMLElement>(selector));
    }, [holder, selector]);
    const shaped = Boolean(texture && isShaped(texture.recipe));
    const surface = texture?.surface;
    useLayoutEffect(() => {
        if (!host || !surface) return;
        host.classList.add("n26-texture-host");
        host.dataset.textureSurface = surface;
        host.toggleAttribute("data-shaped-sample", shaped);
        return () => {
            host.classList.remove("n26-texture-host");
            delete host.dataset.textureSurface;
            host.removeAttribute("data-shaped-sample");
        };
    }, [host, surface, shaped]);
    return host;
}

/** The live card, with a texture behind its header and another behind its body. */
export function CardSample({
    member,
    header,
    body,
}: {
    member: Member;
    header?: SampleTexture;
    body?: SampleTexture;
}) {
    const holder = useRef<HTMLDivElement>(null);
    const top = useHost(holder, ".n26-model-header", header);
    const rest = useHost(holder, ".n26-model-card-panel-tabs", body);
    const { name } = member.card;
    return (
        <div ref={holder}>
            <SheetMember
                plain
                member={member}
                pending=""
                frozen={false}
                csrfToken=""
                openStatus={(event) => event.preventDefault()}
            />
            {top &&
                header &&
                createPortal(
                    <PixelTexture
                        seed={`${name} header`}
                        recipe={header.recipe}
                        {...header.adjustments}
                    />,
                    top,
                )}
            {rest &&
                body &&
                createPortal(
                    <PixelTexture
                        seed={name}
                        recipe={body.recipe}
                        {...body.adjustments}
                    />,
                    rest,
                )}
        </div>
    );
}
