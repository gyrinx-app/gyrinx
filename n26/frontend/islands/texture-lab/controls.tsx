import { useState, type ReactNode } from "react";
import {
    Button,
    Field,
    InlineGroup,
    Input,
    NativeSelect,
    SectionHeading,
    Stack,
    StatusText,
    Text,
} from "../../ui";

export const ditherNames = {
    blue: "Blue noise",
    bayer2: "Bayer 2 × 2",
    bayer4: "Bayer 4 × 4",
    bayer8: "Bayer 8 × 8",
    random: "Random",
};

export const title = (text: string) =>
    text[0].toUpperCase() + text.slice(1).replaceAll("-", " ");

export function Slider({
    label,
    accessibleLabel,
    range: [least, most, step],
    value,
    onChange,
}: {
    label: string;
    accessibleLabel?: string;
    range: [number, number, number];
    value: number;
    onChange: (value: number) => void;
}) {
    return (
        <Text as="label" variant="small" className="block">
            <span className="flex justify-between">
                {label}
                <span className="tabular-nums">{value}</span>
            </span>
            <Input
                className="accent-accent border-0! p-0! bg-transparent!"
                type="range"
                aria-label={accessibleLabel ?? label}
                min={least}
                max={most}
                step={step}
                value={value}
                onChange={(event) => onChange(Number(event.target.value))}
            />
        </Text>
    );
}

export function Choice<T extends string>({
    id,
    label,
    value,
    options,
    name = title,
    onChange,
}: {
    id: string;
    label: string;
    value: T;
    options: readonly T[];
    name?: (option: T) => string;
    onChange: (value: T) => void;
}) {
    return (
        <Field label={label} htmlFor={id}>
            <NativeSelect
                id={id}
                controlSize="sm"
                value={value}
                onChange={(event) => onChange(event.target.value as T)}
            >
                {options.map((option) => (
                    <option key={option} value={option}>
                        {name(option)}
                    </option>
                ))}
            </NativeSelect>
        </Field>
    );
}

export function Section({
    heading,
    badge,
    lead,
    children,
}: {
    heading: string;
    /** A short state shown beside the heading. */
    badge?: ReactNode;
    lead: string;
    children: ReactNode;
}) {
    return (
        <Stack as="section">
            <div>
                <InlineGroup>
                    <SectionHeading level={2}>{heading}</SectionHeading>
                    {badge}
                </InlineGroup>
                <Text variant="caption">{lead}</Text>
            </div>
            {children}
        </Stack>
    );
}

/** The chosen item, with its controls beside it and examples of it below. */
export function Editor({
    heading,
    badge,
    lead,
    actions,
    preview,
    controls,
    children,
}: {
    heading: string;
    badge?: ReactNode;
    lead: string;
    actions?: ReactNode;
    preview: ReactNode;
    controls: ReactNode;
    children?: ReactNode;
}) {
    return (
        <Section {...{ heading, badge, lead }}>
            {actions}
            <div className="n26-lab-editor">
                <div className="n26-lab-columns">
                    <div>{preview}</div>
                    <Stack spacing="generous">{controls}</Stack>
                    {children && <Stack spacing="page">{children}</Stack>}
                </div>
            </div>
        </Section>
    );
}

export function ZoomButtons({
    zoom,
    setZoom,
}: {
    zoom: number;
    setZoom: (zoom: number) => void;
}) {
    return [0.75, 1, 1.25, 2, 4].map((level) => (
        <Button
            key={level}
            size="xs"
            variant={level === zoom ? "primary" : "ghost"}
            aria-pressed={level === zoom}
            onClick={() => setZoom(level)}
        >
            {level * 100}%
        </Button>
    ));
}

/** Copy text and report the result in `message`. */
export function useCopy() {
    const [result, setResult] = useState("");
    async function copy(text: string, done: string) {
        try {
            await navigator.clipboard.writeText(text);
            setResult(done);
        } catch {
            setResult("Your browser blocked copying.");
        }
    }
    return { copy, message: <StatusText>{result}</StatusText> };
}
