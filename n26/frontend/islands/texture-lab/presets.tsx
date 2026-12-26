import { useMemo, useState } from "react";
import { Button, Field, InlineGroup, Input, Stack, Text } from "../../ui";
import { PixelTexture, type Recipe } from "../../pixel-texture";
import { Choice, title } from "./controls";
import {
    longestName,
    nameProblem,
    none,
    unsaved,
    type Lab,
    type Preset,
    type TextureRef,
    type TextureValue,
} from "./lab";
import { frameNames, isShaped, recipeNames } from "./settings";

const supplied = new Set<string>([...recipeNames, ...frameNames]);
/** Supplied names are written as keys. Saved names show as typed. */
export const showName = (name: string) =>
    supplied.has(name) ? title(name) : name;

/** Deep cuts would swallow an element this short. */
export const small = (recipe: Recipe): Recipe => ({
    ...recipe,
    edgeDepth: Math.min(3, recipe.edgeDepth),
});

export const cardClass =
    "block! h-auto! p-1! text-left! aria-pressed:outline-2 aria-pressed:outline-accent";

export function TextureCard({
    name,
    value,
    seed,
    chosen,
    onChoose,
}: {
    name: string;
    value: TextureValue;
    seed: string;
    chosen: boolean;
    onChoose: () => void;
}) {
    const recipe = useMemo(() => small(value.recipe), [value.recipe]);
    return (
        <Button
            variant="ghost"
            aria-pressed={chosen}
            className={cardClass}
            data-texture-surface={value.surface}
            onClick={onChoose}
        >
            <span
                className="n26-texture-host n26-texture-sample n26-texture-thumb"
                data-shaped-sample={isShaped(recipe) || undefined}
            >
                <PixelTexture contained seed={seed} recipe={recipe} />
            </span>
            <Text as="span" variant="caption">
                {showName(name)}
            </Text>
        </Button>
    );
}

/** Choose any texture, including one that has not been saved yet. */
export function TextureChoice({
    id,
    label,
    lab,
    value,
    onChange,
}: {
    id: string;
    label: string;
    lab: Lab;
    value: TextureRef;
    onChange: (value: TextureRef) => void;
}) {
    const options = [
        none,
        ...(lab.texture.from === unsaved ? [unsaved] : []),
        ...lab.textures.map(({ name }) => name),
        ...recipeNames,
    ];
    return (
        <Choice
            id={id}
            label={label}
            value={options.includes(value) ? value : none}
            options={options}
            name={(name) =>
                name === unsaved
                    ? "New texture, not saved"
                    : name === none
                      ? "No texture"
                      : showName(name)
            }
            onChange={onChange}
        />
    );
}

/** Save, name, reset or delete whatever the editor shows. */
export function PresetActions({
    kind,
    from,
    presets,
    changed,
    onSave,
    onReset,
    onDelete,
}: {
    kind: "texture" | "frame";
    from: string;
    presets: Preset<unknown>[];
    changed: boolean;
    onSave: (name: string) => void;
    onReset: () => void;
    onDelete: () => void;
}) {
    const [name, setName] = useState("");
    const saved = presets.some((preset) => preset.name === from);
    const problem = nameProblem(presets, name);
    const usable = Boolean(name.trim()) && !problem;
    return (
        <Stack>
            <form
                onSubmit={(event) => {
                    event.preventDefault();
                    if (!usable) return;
                    onSave(name.trim());
                    setName("");
                }}
            >
                <Field
                    label="Save as a new preset"
                    htmlFor={`${kind}-preset-name`}
                    errors={problem ? [problem] : undefined}
                >
                    <InlineGroup>
                        <Input
                            id={`${kind}-preset-name`}
                            className="w-64!"
                            placeholder="Preset name"
                            maxLength={longestName}
                            value={name}
                            onChange={(event) => setName(event.target.value)}
                        />
                        <Button type="submit" disabled={!usable}>
                            Save preset
                        </Button>
                    </InlineGroup>
                </Field>
            </form>
            <InlineGroup>
                {saved && (
                    <Button
                        size="xs"
                        variant="primary"
                        disabled={!changed}
                        onClick={() => onSave(from)}
                    >
                        Save changes
                    </Button>
                )}
                <Button size="xs" disabled={!changed} onClick={onReset}>
                    Undo changes
                </Button>
                {saved && (
                    <Button size="xs" onClick={onDelete}>
                        Delete preset
                    </Button>
                )}
            </InlineGroup>
        </Stack>
    );
}
