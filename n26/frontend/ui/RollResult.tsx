import type { ReactNode } from "react";
import { choiceRecipes } from "./ChoiceRecipes";

const recipe = choiceRecipes.rollResult;

export function Die({
    value,
    compact = false,
}: {
    value: number;
    compact?: boolean;
}) {
    const die = choiceRecipes.die;
    const faces = die.faces as Record<string, readonly boolean[]>;
    return (
        <span
            className={compact ? `${die.root} text-3xl` : recipe.face}
            role="img"
            aria-label={`A die showing ${value}`}
        >
            {(faces[String(value)] ?? []).map((filled, index) => (
                <span
                    key={index}
                    className={filled ? die.filledPip : die.pip}
                />
            ))}
        </span>
    );
}

export function RollResult({
    total,
    modifier = 0,
    dice,
    faces,
    description,
    actions,
}: {
    total: number;
    modifier?: number;
    dice: string;
    faces?: readonly number[];
    description?: ReactNode;
    actions?: ReactNode;
}) {
    return (
        <section
            className={modifier ? `${recipe.root} max-sm:px-3` : recipe.root}
        >
            <span className={recipe.result}>
                {faces?.length ? (
                    <span className={recipe.faces}>
                        {faces.map((face, index) => (
                            <Die key={index} value={face} />
                        ))}
                    </span>
                ) : (
                    <span className={recipe.numeric} aria-hidden="true">
                        {total}
                    </span>
                )}
                <span className={recipe.body}>
                    {modifier !== 0 && (
                        <span className={recipe.heading}>
                            Total {total + modifier}
                        </span>
                    )}
                    <span
                        className={
                            modifier ? recipe.description : recipe.heading
                        }
                    >
                        Rolled {total}{" "}
                        <span
                            className={`${recipe.diceLabel} whitespace-nowrap`}
                        >
                            {dice === "2D6" ? "on" : "on a"} {dice}
                        </span>
                    </span>
                    {modifier !== 0 && (
                        <span className={recipe.description}>
                            Modifiers {modifier < 0 ? "−" : "+"}
                            {Math.abs(modifier)}
                        </span>
                    )}
                    {description && (
                        <span className={recipe.description}>
                            {description}
                        </span>
                    )}
                </span>
            </span>
            {actions && <span className={recipe.actions}>{actions}</span>}
        </section>
    );
}
