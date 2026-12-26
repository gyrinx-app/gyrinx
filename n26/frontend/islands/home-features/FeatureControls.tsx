import { useEffect, useState } from "react";
import { Button, Icon } from "../../ui";

export interface Props {
    trackId: string;
}

export function FeatureControls({ trackId }: Props) {
    const [index, setIndex] = useState(0);
    const [cards, setCards] = useState<Element[]>([]);
    useEffect(() => {
        const track = document.getElementById(trackId);
        if (!track) return;
        const items = Array.from(track.children);
        setCards(items);
        const update = () => {
            const stride =
                (track.scrollWidth - track.clientWidth) / (items.length - 1);
            setIndex(stride ? Math.round(track.scrollLeft / stride) : 0);
        };
        update();
        track.addEventListener("scroll", update);
        return () => track.removeEventListener("scroll", update);
    }, [trackId]);

    function showCard(i: number) {
        cards[i]?.scrollIntoView({ inline: "start", block: "nearest" });
    }

    return (
        <div className="flex items-center justify-center gap-2">
            <Button
                variant="ghost"
                aria-label="Previous card"
                disabled={index === 0}
                onClick={() => showCard(index - 1)}
            >
                <Icon name="chevron-left" className="size-4" />
            </Button>
            {cards.map((card, i) => (
                <Button
                    key={i}
                    variant="ghost"
                    aria-current={i === index}
                    aria-label={
                        card.querySelector("h2")?.textContent ?? String(i + 1)
                    }
                    onClick={() => showCard(i)}
                >
                    <span
                        className={
                            index === i
                                ? "size-2 bg-accent"
                                : "size-2 border border-current"
                        }
                    />
                </Button>
            ))}
            <Button
                variant="ghost"
                aria-label="Next card"
                disabled={index >= cards.length - 1}
                onClick={() => showCard(index + 1)}
            >
                <Icon name="chevron-right" className="size-4" />
            </Button>
        </div>
    );
}
