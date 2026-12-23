// Adapted from the #3288 design exploration (a4a14fbf). Keep its two-line
// name fit and paper treatment isolated from the production model card.
import { useLayoutEffect, useState, useRef, type CSSProperties } from "react";
import {
    SectionHeading,
    Text,
    ActionMenu,
    ButtonLink,
    Icon,
    ModelCardTabs,
    type ModelCardData,
    type Member,
} from "../../ui";

export function Reference({
    card,
    member,
    colour,
    reader,
    editing,
}: {
    card: ModelCardData;
    member: Member;
    colour: string;
    reader: boolean;
    editing: boolean;
}) {
    const editHref = member.editHref;
    const image = card.stored.imageHref;
    return (
        <article
            className="n26-card-reference"
            style={
                {
                    "--reference-colour": "var(--color-" + colour + "-500)",
                } as CSSProperties
            }
        >
            <header
                className="grid grid-cols-[minmax(0,1fr)_4rem] items-center"
                style={{ "--tear": nameplateEdge(card.name) } as CSSProperties}
            >
                <ModelName model={card} owner={member.ownedBy} />
                <Text as="div" variant="fine" className="text-center">
                    {image ? (
                        <img
                            src={image}
                            alt={card.name}
                            className="h-12 w-full object-cover"
                        />
                    ) : (
                        <div className="grid h-12 place-items-center">
                            {!reader && (
                                <Icon name="image" className="size-4" />
                            )}
                        </div>
                    )}
                    <Text as="div" variant="strong" className="py-0.5">
                        {card.rating}¢
                    </Text>
                </Text>
            </header>
            {!editing && member.actions.length > 0 && (
                <ButtonLink
                    variant="ghost"
                    size="xs"
                    href="#actions"
                    className="w-full"
                >
                    <Icon name="circle-fading-arrow-up" className="size-4" />
                    {member.actions.length > 1
                        ? "Multiple actions available"
                        : member.actions[0]}
                    <Icon name="arrow-right" className="size-4" />
                </ButtonLink>
            )}
            <ModelCardTabs
                card={card}
                lore={{ ...member.lore, editHref }}
                notes={{ ...member.notes, editHref }}
                actions={
                    !reader && (
                        <>
                            {image && (
                                <ButtonLink
                                    size="xs"
                                    variant="ghost"
                                    href="#picture"
                                    aria-label="Show picture"
                                >
                                    <Icon name="image" className="size-3.5" />
                                </ButtonLink>
                            )}
                            {card.stored.modelCardsHref && (
                                <ButtonLink
                                    size="xs"
                                    variant="ghost"
                                    href="#cards"
                                    aria-label="Model cards"
                                >
                                    <Icon name="layers" className="size-3.5" />
                                </ButtonLink>
                            )}
                            <ButtonLink
                                size="xs"
                                variant="ghost"
                                href="#edit"
                                aria-label={editing ? "Rename" : "Edit"}
                            >
                                <Icon
                                    name={editing ? "pencil" : "cog"}
                                    className="size-3.5"
                                />
                            </ButtonLink>
                            {member.equipHref && (
                                <ButtonLink
                                    size="xs"
                                    variant="ghost"
                                    href="#equipment"
                                    aria-label="Equip"
                                >
                                    <Icon
                                        name="layout-grid"
                                        className="size-3.5"
                                    />
                                </ButtonLink>
                            )}
                            {member.menu && <ActionMenu {...member.menu} />}
                        </>
                    )
                }
            />
        </article>
    );
}
function ModelName({
    model,
    owner,
}: {
    model: ModelCardData;
    owner: string | null;
}) {
    const pet = !!owner;
    const copyRef = useRef<HTMLDivElement>(null),
        profileRef = useRef<HTMLDivElement>(null);
    const [layout, setLayout] = useState({
        split: model.name.length,
        reserve: 0,
    });
    const characters = Array.from(model.name);
    const wrapped = layout.split < characters.length;

    useLayoutEffect(() => {
        const context = document.createElement("canvas").getContext("2d");
        if (!context) return;
        let cancelled = false;
        const fit = () => {
            const heading = copyRef.current?.querySelector("h2");
            if (cancelled || !copyRef.current || !heading) return;
            const width = copyRef.current.clientWidth;
            if (!width) return;
            context.font = getComputedStyle(heading).font;
            const reserve = profileRef.current
                ? profileRef.current.offsetWidth + 6
                : 0;
            const name = Array.from(model.name);
            let split = name.length;
            // Measure only the first line. CSS truncates the remaining text beside the profile.
            if (
                context.measureText(model.name).width + (pet ? 19 : 0) >
                    width &&
                width - reserve >
                    context.measureText("…").width + (pet ? 19 : 0)
            ) {
                let low = 0,
                    high = name.length;
                while (low < high) {
                    const middle = Math.ceil((low + high) / 2);
                    if (
                        context.measureText(name.slice(0, middle).join(""))
                            .width <= width
                    )
                        low = middle;
                    else high = middle - 1;
                }
                split = Math.max(1, low);
                for (let index = split - 1; index > 0; index--) {
                    if (/\s/.test(name[index])) {
                        split = index + 1;
                        break;
                    }
                }
            }
            setLayout((previous) =>
                previous.split === split &&
                Math.abs(previous.reserve - reserve) < 0.5
                    ? previous
                    : { split, reserve },
            );
        };
        const observer = new ResizeObserver(fit);
        if (copyRef.current) observer.observe(copyRef.current);
        if (profileRef.current) observer.observe(profileRef.current);
        fit();
        document.fonts.ready.then(fit);
        return () => {
            cancelled = true;
            observer.disconnect();
        };
    }, [model.name, model.profileName, model.stored.statusLabel, pet]);

    return (
        <div
            className="gang-name-copy"
            ref={copyRef}
            data-wrapped={wrapped}
            style={
                {
                    "--name-profile-reserve": `${layout.reserve}px`,
                } as CSSProperties
            }
        >
            <SectionHeading level={2} variant="card" title={model.name}>
                <span className="gang-name-line">
                    <span className="gang-name-part">
                        {characters.slice(0, layout.split).join("")}
                    </span>
                    {pet && !wrapped && (
                        <Icon name="cat" className="size-3.5" />
                    )}
                </span>
                {wrapped && (
                    <span className="gang-name-line gang-name-continuation">
                        <span className="gang-name-part">
                            {characters.slice(layout.split).join("")}
                        </span>
                        {pet && <Icon name="cat" className="size-3.5" />}
                    </span>
                )}
            </SectionHeading>
            <div
                ref={profileRef}
                className="flex w-fit max-w-full shrink-0 items-center gap-1"
            >
                <Text
                    as="span"
                    variant="fine"
                    className="gang-profile-type truncate"
                    title={model.profileName}
                >
                    {model.profileName}
                </Text>
                {model.stored.statusLabel && (
                    <Text
                        as="span"
                        variant="fine"
                        className="shrink-0 bg-white/15 px-1"
                    >
                        {model.stored.statusLabel}
                    </Text>
                )}
            </div>
        </div>
    );
}

// Name-seeded polygon with shallow pixel depths to keep the tear clear of text.
function nameplateEdge(name: string) {
    let seed = 2166136261;
    for (const character of name.normalize("NFC")) {
        seed = Math.imul(seed ^ character.codePointAt(0)!, 16777619);
    }
    const random = () => {
        seed += 0x6d2b79f5;
        let value = Math.imul(seed ^ (seed >>> 15), 1 | seed);
        value ^= value + Math.imul(value ^ (value >>> 7), 61 | value);
        return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
    };
    const edge = (bottom: boolean) => {
        let drift = 0;
        return Array.from({ length: 49 }, (_, index) => {
            if (index % 6 === 0) drift = random() * 1.8;
            const x =
                index === 0 || index === 48
                    ? (index / 48) * 100
                    : ((index + (random() - 0.5) * 0.9) / 48) * 100;
            const nick = random() < 0.12 ? random() * 1.6 : 0;
            const depth = (0.3 + drift + random() * 1.6 + nick).toFixed(2);
            return `${x.toFixed(2)}% ${bottom ? `calc(100% - ${depth}px)` : `${depth}px`}`;
        });
    };
    const top = ["0% 0", "100% 0"];
    return `polygon(${[...top, ...edge(true).reverse()].join(",")})`;
}
