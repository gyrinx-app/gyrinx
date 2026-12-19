import type { ReactNode } from "react";
import {
    Button,
    Field,
    InlineGroup,
    Link,
    NativeSelect,
    SearchBar,
    Stack,
    Text,
    type FilterOption,
} from "./index";

export type FilterChoiceField = {
    id: string;
    name: string;
    label: string;
    value: string;
    options: FilterOption[];
    /** Supply the empty choice's label only if options omit it. */
    blank?: string;
    errors?: string[];
};

/** A labelled select that restores the submitted choice and its field errors. */
export function FilterChoice({ field }: { field: FilterChoiceField }) {
    return (
        <Field label={field.label} htmlFor={field.id} errors={field.errors}>
            <NativeSelect
                name={field.name}
                defaultValue={field.value}
                className="text-ellipsis"
            >
                {field.blank !== undefined && (
                    <option value="">{field.blank}</option>
                )}
                {field.options.map((option) => (
                    <option key={option.value} value={option.value}>
                        {option.label}
                    </option>
                ))}
            </NativeSelect>
        </Field>
    );
}

export type FilterFormProps = {
    action: string;
    /** Include only while the results have a filter or non-default sort. */
    clearHref?: string;
    summary?: string;
    /** The optional search field submits as q. */
    search?: { label: string; value: string };
    children: ReactNode;
};

/** Submit related fields together with GET so the filtered list has a shareable URL. */
export function FilterForm({
    action,
    clearHref,
    summary,
    search,
    children,
}: FilterFormProps) {
    // Under search, two short choices fit once each has 10rem plus the gap.
    const columns = search
        ? "@min-[21rem]:grid-cols-2"
        : "sm:grid-cols-2 lg:max-w-2xl";
    return (
        <form
            method="get"
            action={action}
            className={search ? "@container max-w-xl" : undefined}
        >
            <Stack spacing="roomy">
                {search && (
                    <SearchBar
                        name="q"
                        label={search.label}
                        value={search.value}
                    />
                )}
                <div className={`grid grid-cols-1 gap-4 ${columns}`}>
                    {children}
                </div>
                <InlineGroup variant="roomy">
                    <Button type="submit" size="sm">
                        Apply filters
                    </Button>
                    {clearHref && <Link href={clearHref}>Clear filters</Link>}
                    {summary && <Text variant="supporting">{summary}</Text>}
                </InlineGroup>
            </Stack>
        </form>
    );
}
