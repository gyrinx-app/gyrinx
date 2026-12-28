import { useState, type ReactNode } from "react";
import {
    Badge,
    Button,
    Field,
    InlineGroup,
    Input,
    NativeSelect,
    Stack,
    Text,
} from "../../ui";
import { Editor, Section, title } from "./controls";
import {
    appTextures,
    isChanged,
    isSaved,
    longestName,
    nameProblem,
    none,
    open,
    presetFor,
    remove,
    save,
    scratch,
    supplied,
    type Kind,
    type Lab,
    type Ref,
    type Values,
} from "./lab";
import type { ChangeLab } from "./TextureLab";

/** Supplied names are written as keys. Saved names show as typed. */
export const showName = (kind: Kind, name: string) =>
    Object.hasOwn(supplied[kind], name) ? title(name) : name;

/** Choose a saved or supplied preset for something that uses one. */
export function PresetChoice({
    id,
    label,
    kind,
    lab,
    value,
    disabled,
    onChange,
}: {
    id: string;
    label: string;
    kind: Kind;
    lab: Lab;
    value: Ref;
    disabled?: boolean;
    onChange: (value: Ref) => void;
}) {
    const own = lab.presets[kind];
    return (
        <Field label={label} htmlFor={id}>
            <NativeSelect
                id={id}
                controlSize="sm"
                value={value}
                disabled={disabled}
                onChange={(event) => onChange(event.target.value)}
            >
                <option value={none}>None</option>
                {own.length > 0 && (
                    <optgroup label="Your presets">
                        {own.map(({ name }) => (
                            <option key={name} value={name}>
                                {name}
                            </option>
                        ))}
                    </optgroup>
                )}
                <optgroup label="Supplied">
                    {Object.keys(supplied[kind]).map((name) => (
                        <option key={name} value={name}>
                            {title(name)}
                        </option>
                    ))}
                </optgroup>
            </NativeSelect>
        </Field>
    );
}

export function GalleryCard({
    label,
    chosen,
    onChoose,
    children,
    ...props
}: {
    label: string;
    chosen: boolean;
    onChoose: () => void;
    children: ReactNode;
    "data-texture-surface"?: string;
}) {
    return (
        <Button
            {...props}
            variant="ghost"
            aria-pressed={chosen}
            className="block! h-auto! p-1! text-left! aria-pressed:outline-2 aria-pressed:outline-accent"
            onClick={onChoose}
        >
            {children}
            <Text as="span" variant="caption">
                {label}
            </Text>
        </Button>
    );
}

function NameForm({
    kind,
    lab,
    label,
    submit,
    primary,
    onSave,
}: {
    kind: Kind;
    lab: Lab;
    label: string;
    submit: string;
    primary: boolean;
    onSave: (name: string) => void;
}) {
    const [name, setName] = useState("");
    const problem = nameProblem(lab, kind, name);
    const usable = Boolean(name.trim()) && !problem;
    return (
        <form
            onSubmit={(event) => {
                event.preventDefault();
                if (!usable) return;
                onSave(name.trim());
                setName("");
            }}
        >
            <Field
                label={label}
                htmlFor={`${kind}-preset-name`}
                errors={problem ? [problem] : undefined}
            >
                <InlineGroup>
                    <Input
                        id={`${kind}-preset-name`}
                        className="w-64!"
                        maxLength={longestName}
                        value={name}
                        onChange={(event) => setName(event.target.value)}
                    />
                    <Button
                        type="submit"
                        variant={primary ? "primary" : "default"}
                        disabled={!usable}
                    >
                        {submit}
                    </Button>
                </InlineGroup>
            </Field>
        </form>
    );
}

/**
 * One kind of preset: the saved ones, the starting points for a new one, and an
 * editor for whichever is open.
 */
export function PresetMaker<K extends Kind>({
    kind,
    lab,
    change,
    gallery,
    thumb,
    more,
    preview,
    controls,
    children,
}: {
    kind: K;
    lab: Lab;
    change: ChangeLab;
    /** Classes for the grid that holds each gallery. */
    gallery: string;
    /** Draw one gallery card. */
    thumb: (
        name: string,
        value: Values[K],
        card: { label: string; chosen: boolean; onChoose: () => void },
    ) => ReactNode;
    /** Further starting points. */
    more?: (choose: (from: string) => void, from: string) => ReactNode;
    preview: ReactNode;
    controls: ReactNode;
    children: ReactNode;
}) {
    const { from } = lab.drafts[kind];
    const saved = isSaved(lab, kind, from);
    const changed = isChanged(lab, kind);
    const name = showName(kind, from);
    const what = saved ? name : `your new ${kind}`;
    const choose = (next: string) => {
        if (next === from) return;
        change(
            (old) => open(old, kind, next),
            changed ? `You left ${what} without saving your changes.` : "",
        );
    };
    const card = (option: string, value: Values[K]) =>
        thumb(option, value, {
            label: showName(kind, option),
            chosen: option === from,
            onChoose: () => choose(option),
        });
    const own = lab.presets[kind];
    const starts = supplied[kind] as Record<string, Values[K]>;

    return (
        <Stack spacing="page">
            <Section
                heading={`Your ${kind} presets`}
                lead={
                    own.length
                        ? "Choose one to edit it."
                        : `You have none yet. Start a new ${kind} below, then save it.`
                }
            >
                {own.length > 0 && (
                    <div className={gallery}>
                        {own.map(({ name }) =>
                            card(name, presetFor(lab, kind, name)!),
                        )}
                    </div>
                )}
            </Section>
            {kind === "texture" && (
                <Section
                    heading="Used in Gyrinx"
                    lead="Choose a texture to edit a copy. Save it under a new name to try it in the UI library."
                >
                    <div className={gallery}>
                        {Object.keys(appTextures).map((name) =>
                            card(name, starts[name]),
                        )}
                    </div>
                </Section>
            )}
            <Section
                heading={`Start a new ${kind}`}
                lead="Start from scratch or from a copy of one of these."
            >
                <InlineGroup>
                    <Button onClick={() => choose(scratch)}>
                        Start from scratch
                    </Button>
                </InlineGroup>
                <div className={gallery}>
                    {Object.entries(starts)
                        .filter(
                            ([name]) =>
                                kind !== "texture" ||
                                !Object.hasOwn(appTextures, name),
                        )
                        .map(([name, value]) => card(name, value))}
                </div>
                {more?.(choose, from)}
            </Section>
            <Editor
                heading={saved ? `Edit ${name}` : `New ${kind}`}
                badge={
                    saved ? (
                        changed ? (
                            <Badge>Unsaved changes</Badge>
                        ) : (
                            <Badge color="green">Saved preset</Badge>
                        )
                    ) : (
                        <Badge color="ink">Not saved yet</Badge>
                    )
                }
                lead={
                    saved
                        ? "Your changes show here only. Update the preset to show them everywhere it is used."
                        : from === scratch
                          ? "Started from scratch. Save it as a preset to use it in the UI library."
                          : `Started from a copy of ${name}. Save it as a preset to use it in the UI library.`
                }
                actions={
                    <Stack>
                        {saved && (
                            <InlineGroup>
                                <Button
                                    variant="primary"
                                    disabled={!changed}
                                    onClick={() =>
                                        change((old) => save(old, kind, from))
                                    }
                                >
                                    Update preset
                                </Button>
                                <Button
                                    onClick={() =>
                                        change(
                                            (old) => remove(old, kind, from),
                                            `You deleted ${name}.`,
                                        )
                                    }
                                >
                                    Delete preset
                                </Button>
                            </InlineGroup>
                        )}
                        <NameForm
                            key={`${saved}`}
                            kind={kind}
                            lab={lab}
                            label={
                                saved
                                    ? "Save as another preset"
                                    : "Name this preset"
                            }
                            submit={saved ? "Save a copy" : "Save preset"}
                            primary={!saved}
                            onSave={(name) =>
                                change((old) => save(old, kind, name))
                            }
                        />
                        <InlineGroup>
                            <Button
                                size="xs"
                                disabled={!changed}
                                onClick={() =>
                                    change(
                                        (old) => open(old, kind, from),
                                        `You undid your changes to ${what}.`,
                                    )
                                }
                            >
                                Undo changes
                            </Button>
                        </InlineGroup>
                    </Stack>
                }
                preview={preview}
                controls={controls}
            >
                <Section
                    heading="On app elements"
                    lead={`How this ${kind} looks on parts of the app. Choose where to use it in the UI library.`}
                >
                    {children}
                </Section>
            </Editor>
        </Stack>
    );
}
