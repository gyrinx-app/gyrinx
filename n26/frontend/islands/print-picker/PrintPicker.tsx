import { useLayoutEffect, useRef, useState } from "react";
import { Checkbox, CheckboxCard, Stack, StatusText, Text } from "../../ui";

export type PrintWeapon = {
    id: string;
    label: string;
    slots: number;
    slotsLabel: string;
    rating: number;
    ticked: boolean;
};

export type PrintModel = {
    id: string;
    name: string;
    profileName: string;
    rating: number;
    baseRating: number;
    ticked: boolean;
    hasWeapons: boolean;
    weapons: PrintWeapon[];
};

export type PrintPickerProps = {
    /**
     * Hidden field indicating that checkbox values were submitted; empty omits
     * it.
     */
    marker: string;
    slotBudget: number;
    models: PrintModel[];
    /**
     * Checkbox state read before mount, keyed by ID and taking precedence over
     * ticked.
     */
    shown?: {
        fighters: Record<string, boolean>;
        weapons: Record<string, boolean>;
    };
    /** Checkbox to refocus after mounting, identified by field name and value. */
    focus?: { name: string; value: string } | null;
};

/**
 * Submit fighter and weapon selections through the containing form. Disabled
 * weapon checkboxes retain their state but submit nothing while their model is
 * unticked.
 *
 * Totals are local previews; printing recalculates them. The hidden marker
 * distinguishes an empty selection from a missing picker.
 */
export function PrintPicker({
    marker,
    slotBudget,
    models,
    shown,
    focus = null,
}: PrintPickerProps) {
    const root = useRef<HTMLDivElement>(null);
    const [pickedModels, setPickedModels] = useState(
        () =>
            new Set(
                models
                    .filter(
                        (model) => shown?.fighters[model.id] ?? model.ticked,
                    )
                    .map((model) => model.id),
            ),
    );
    const [pickedWeapons, setPickedWeapons] = useState(
        () =>
            new Set(
                models.flatMap((model) =>
                    model.weapons
                        .filter(
                            (weapon) =>
                                shown?.weapons[weapon.id] ?? weapon.ticked,
                        )
                        .map((weapon) => weapon.id),
                ),
            ),
    );

    useLayoutEffect(() => {
        if (!focus) return;
        const find = (name: string, value: string) =>
            Array.from(
                root.current?.querySelectorAll<HTMLInputElement>(
                    `input[name="${name}"]`,
                ) ?? [],
            ).find((input) => input.value === value);
        let box = find(focus.name, focus.value);
        if (box?.disabled) {
            // A disabled weapon checkbox cannot receive focus; use its
            // model's enabling checkbox.
            const holder = models.find((model) =>
                model.weapons.some((weapon) => weapon.id === focus.value),
            );
            box = holder && find("fighters", holder.id);
        }
        box?.focus();
    }, [focus, models]);

    function toggle(
        set: (update: (previous: Set<string>) => Set<string>) => void,
        id: string,
        on: boolean,
    ) {
        set((previous) => {
            const next = new Set(previous);
            if (on) next.add(id);
            else next.delete(id);
            return next;
        });
    }

    const total = models
        .filter((model) => pickedModels.has(model.id))
        .reduce(
            (sum, model) =>
                sum +
                model.baseRating +
                model.weapons
                    .filter((weapon) => pickedWeapons.has(weapon.id))
                    .reduce((weapons, weapon) => weapons + weapon.rating, 0),
            0,
        );

    return (
        <Stack spacing="roomy" ref={root}>
            {marker && <input type="hidden" name={marker} value="1" />}
            <div className="grid auto-rows-min grid-cols-1 gap-4 md:grid-cols-2">
                {models.map((model) => {
                    const picked = pickedModels.has(model.id);
                    const slots = model.weapons
                        .filter((weapon) => pickedWeapons.has(weapon.id))
                        .reduce((used, weapon) => used + weapon.slots, 0);
                    return (
                        <CheckboxCard
                            key={model.id}
                            className="h-full"
                            name="fighters"
                            value={model.id}
                            label={model.name}
                            description={model.profileName}
                            checked={picked}
                            onCheckedChange={(on) =>
                                toggle(setPickedModels, model.id, on)
                            }
                            meta={
                                <>
                                    {model.hasWeapons && (
                                        <span
                                            className={`shrink-0 text-xs tabular-nums ${
                                                slots > slotBudget
                                                    ? "font-medium text-amber-600 dark:text-amber-400"
                                                    : "text-muted"
                                            }`}
                                            title={`Weapon slots used (${slotBudget} per card)`}
                                        >
                                            {slots}/{slotBudget} slots
                                        </span>
                                    )}
                                    <Text
                                        as="span"
                                        variant="supporting"
                                        className="shrink-0 tabular-nums"
                                    >
                                        {model.rating}¢
                                    </Text>
                                </>
                            }
                        >
                            {model.weapons.length > 0 &&
                                model.weapons.map((weapon) => (
                                    <label
                                        key={weapon.id}
                                        className="flex min-h-9 cursor-pointer items-center gap-2.5 rounded-control px-1 hover:bg-ink-500/5"
                                    >
                                        <Checkbox
                                            name="weapons"
                                            value={weapon.id}
                                            checked={pickedWeapons.has(
                                                weapon.id,
                                            )}
                                            disabled={!picked}
                                            onChange={(event) =>
                                                toggle(
                                                    setPickedWeapons,
                                                    weapon.id,
                                                    event.target.checked,
                                                )
                                            }
                                        />
                                        <Text
                                            as="span"
                                            variant="small-strong"
                                            className="min-w-0 flex-1 truncate"
                                        >
                                            {weapon.label}
                                        </Text>
                                        {weapon.slotsLabel && (
                                            <Text
                                                as="span"
                                                variant="caption"
                                                className="shrink-0"
                                            >
                                                {weapon.slotsLabel}
                                            </Text>
                                        )}
                                        <Text
                                            as="span"
                                            variant="caption"
                                            className="shrink-0 tabular-nums"
                                        >
                                            {weapon.rating}¢
                                        </Text>
                                    </label>
                                ))}
                        </CheckboxCard>
                    );
                })}
            </div>
            <Text
                as="div"
                variant="small"
                className="flex flex-wrap items-center justify-end gap-x-6 gap-y-1"
            >
                <StatusText as="span" variant="muted">
                    Crew total{" "}
                    <Text
                        as="span"
                        variant="name"
                        className="ml-1 tabular-nums"
                    >
                        {total}¢
                    </Text>
                </StatusText>
            </Text>
        </Stack>
    );
}
