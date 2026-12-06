import { useRef } from "react";
import { Icon, SectionHeading } from "../../ui";
import { useFittedRules } from "./useFittedRules";

export type Card = {
    pk: string;
    name: string;
    table_name: string;
    dice_label: string;
    roll: number;
    timing: string;
    effect: string;
    reference: string;
    tableKey: string;
    /** Drawn as a bonus, outside the ranks' allowance. */
    bonus?: boolean;
};
const referenceText = (reference: string) =>
    reference.replace(/^(Pages?\s+[\d/–—, -]+?)\s+-\s+(.+)$/i, "$2 · $1");

export function TacticCard({
    card,
    selected,
    printView,
    onToggle,
}: {
    card: Card;
    selected: boolean;
    printView: boolean;
    onToggle: () => void;
}) {
    const content = useRef<HTMLDivElement>(null);
    useFittedRules(content, card);
    const referenceOnly =
        !printView && !card.timing && !card.effect && Boolean(card.reference);

    return (
        <article
            className="n26-tactic-card"
            data-tactic-card={card.name}
            aria-labelledby={`tactic-${card.pk}`}
            role={printView ? undefined : "checkbox"}
            aria-checked={printView ? undefined : selected}
            tabIndex={printView ? undefined : 0}
            onClick={printView ? undefined : () => onToggle()}
            onKeyDown={
                printView
                    ? undefined
                    : (event) => {
                          if (event.key === " " || event.key === "Enter") {
                              event.preventDefault();
                              event.stopPropagation();
                              onToggle();
                          }
                      }
            }
        >
            <header className="n26-tactic-nameplate">
                <SectionHeading
                    level={3}
                    variant="card"
                    id={`tactic-${card.pk}`}
                    title={card.name}
                >
                    {card.name}
                </SectionHeading>
            </header>
            <div className="n26-tactic-content" ref={content}>
                <div className="n26-tactic-rules">
                    {referenceOnly && (
                        <div className="n26-tactic-rule">
                            <SectionHeading
                                level={4}
                                variant="supporting-label"
                            >
                                Book reference
                            </SectionHeading>
                            <p>{referenceText(card.reference)}</p>
                        </div>
                    )}
                    {card.timing.length > 0 && (
                        <div className="n26-tactic-rule">
                            <SectionHeading
                                level={4}
                                variant="supporting-label"
                            >
                                Timing
                            </SectionHeading>
                            <p>{card.timing}</p>
                        </div>
                    )}
                    {card.effect.length > 0 && (
                        <div className="n26-tactic-rule">
                            <SectionHeading
                                level={4}
                                variant="supporting-label"
                            >
                                Effect
                            </SectionHeading>
                            <p>{card.effect}</p>
                        </div>
                    )}
                    {card.bonus && (
                        <p className="n26-tactic-bonus">Bonus card</p>
                    )}
                </div>
            </div>
            <div className="n26-tactic-strip">
                <span>{card.table_name} gang tactics</span>
                <span className="n26-tactic-roll">
                    {card.dice_label} <strong>{card.roll}</strong>
                </span>
            </div>
            {card.reference && !referenceOnly && (
                <footer className="n26-tactic-footer">
                    <Icon name="book-open" strokeWidth={1.7} />
                    <p>{referenceText(card.reference)}</p>
                </footer>
            )}
        </article>
    );
}
