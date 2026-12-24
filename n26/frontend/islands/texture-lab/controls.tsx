import type { ReactNode } from "react";
import {
    Field,
    Input,
    NativeSelect,
    SectionHeading,
    Stack,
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
    range: [least, most, step],
    value,
    onChange,
}: {
    label: string;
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
    lead,
    children,
}: {
    heading: string;
    lead: string;
    children: ReactNode;
}) {
    return (
        <Stack as="section">
            <div>
                <SectionHeading level={2}>{heading}</SectionHeading>
                <Text variant="caption">{lead}</Text>
            </div>
            {children}
        </Stack>
    );
}
