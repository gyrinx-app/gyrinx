import { useRef } from "react";
import { fighterRecipes, PixelTexture } from "../../pixel-texture";
import { Icon, RichText, SectionHeading, type RichTextNode } from "../../ui";
import { useFittedRules } from "./useFittedRules";

export type Card = {
    pk: string;
    name: string;
    table_name: string;
    dice_label: string;
    roll: number;
    notes: string;
    notes_revision: number;
    notes_content: RichTextNode[];
    timing: string;
    effect: string;
    reference: string;
    tableKey: string;
    /** Drawn as a bonus, outside the ranks' allowance. */
    developed?: boolean;
    bonus?: boolean;
};
const referenceText = (reference: string) =>
    reference.replace(/^(Pages?\s+[\d/–—, -]+?)\s+-\s+(.+)$/i, "$2 · $1");

export function TacticCard({
    card,
    selected,
    printView,
    plain = false,
    onToggle,
}: {
    card: Card;
    selected: boolean;
    printView: boolean;
    plain?: boolean;
    onToggle: () => void;
}) {
    const content = useRef<HTMLDivElement>(null);
    useFittedRules(content, card.notes, printView);
    const textured = !printView && !plain;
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
            {textured && (
                <PixelTexture seed={card.pk} recipe={fighterRecipes.body} />
            )}
            <header className="n26-tactic-nameplate">
                {textured && (
                    <PixelTexture
                        seed={card.pk + " header"}
                        recipe={fighterRecipes.header}
                    />
                )}
                <SectionHeading
                    level={3}
                    variant="card"
                    id={`tactic-${card.pk}`}
                    title={card.name}
                >
                    {card.name}
                </SectionHeading>
                {card.developed && (
                    <span className="n26-tactic-bonus">Developed</span>
                )}
                {card.bonus && <span className="n26-tactic-bonus">Bonus</span>}
            </header>
            <div className="n26-tactic-content" ref={content}>
                {card.notes ? (
                    <RichText
                        className="n26-tactic-rules rich-text"
                        content={card.notes_content}
                    />
                ) : (
                    <>
                        {!printView && (
                            <p className="print:hidden">No notes yet.</p>
                        )}
                        <div
                            className={`n26-tactic-notes-lines${printView ? "" : " hidden print:block"}`}
                            aria-label="Space for notes"
                        />
                    </>
                )}
            </div>
            <div className="n26-tactic-strip">
                <span className="n26-tactic-set" data-table={card.table_name}>
                    {card.table_name} gang tactics
                </span>
                <span className="n26-tactic-roll">
                    {card.dice_label} <strong>{card.roll}</strong>
                </span>
            </div>
            {card.reference && (
                <footer className="n26-tactic-footer">
                    <Icon name="book-open" strokeWidth={1.7} />
                    <p>{referenceText(card.reference)}</p>
                </footer>
            )}
        </article>
    );
}
