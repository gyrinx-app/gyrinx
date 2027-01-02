import { useEffect, useRef, useState } from "react";
import {
    Button,
    ButtonLink,
    Checkbox,
    Field,
    FieldErrorSummary,
    FieldErrors,
    FormActions,
    FormSection,
    InlineGroup,
    Input,
    NativeSelect,
    SectionHeading,
    SplitRow,
    Stack,
    TabLinks,
    Text,
    Textarea,
    type TabLink,
} from "../../ui";
import { PickList } from "../../ui/PickList";

type EditorField = {
    key: string;
    name: string;
    id: string;
    label: string;
    help: string;
    errors: string[];
    required: boolean;
    kind: "text" | "textarea" | "number" | "checkbox" | "select" | "multiple";
    value: string;
    min?: number | null;
    max?: number | null;
    maxLength?: number | null;
    checked?: boolean;
    options?: { value: string; label: string }[];
    selected?: string[];
};

export type AllianceAuthoringProps = {
    csrfToken: string;
    staged: boolean;
    pickUrl: string;
    groupUrl: string;
    publication: {
        rows: {
            label: string;
            name: string;
            url: string;
            status: string;
            release: string;
        }[];
        hasList: boolean;
        hasOffer: boolean;
    } | null;
    tabs: TabLink[];
    section: "terms" | "formation" | "benefits" | "drawbacks";
    entries: {
        name: string;
        position: number;
        detail: string;
        timing?: string;
        url: string;
        link?: string;
        linkLabel?: string;
    }[];
    editing: string;
    path: string;
    postUrl: string;
    fields: EditorField[];
    errors: string[];
};

// The list comes from the slot's picklist. The remaining choices select
// current game objects and use only the filters relevant to that source.
const sources: Record<string, string[]> = {
    slot: ["slot", "target"],
    fighter: [
        "required",
        "subtype",
        "exclude",
        "profile_type",
        "purpose",
        "power_picklist",
    ],
    holding: ["required", "asset_type", "purpose"],
};

function EditorFields({ fields }: Pick<AllianceAuthoringProps, "fields">) {
    const [source, setSource] = useState(
        fields.find((field) => field.key === "kind")?.value,
    );
    const [selectedPurpose, setSelectedPurpose] = useState(
        fields.find((field) => field.key === "purpose")?.value,
    );
    return fields.map((field) => {
        if (field.key === "power_picklist" && selectedPurpose !== "awakening") {
            return null;
        }
        if (
            source &&
            !["prompt", "kind", "position"].includes(field.key) &&
            !sources[source]?.includes(field.key)
        ) {
            return null;
        }
        if (field.kind === "multiple") {
            const houses = field.key === "strong_with";
            const picks = (
                <Stack
                    key={field.key}
                    as={houses ? "fieldset" : "div"}
                    spacing="compact"
                >
                    {houses && (
                        <Text as="legend" variant="strong">
                            {field.label}
                        </Text>
                    )}
                    <Text variant="supporting">{field.help}</Text>
                    <PickList
                        name={field.name}
                        groups={[]}
                        grouped={false}
                        addable={(field.options ?? []).map(
                            ({ value, label }) => ({
                                key: value,
                                name: label,
                                detail: "",
                                grantedBy: "",
                                fixedBecause: "",
                                picked:
                                    field.selected?.includes(value) ?? false,
                            }),
                        )}
                        addLabel={
                            houses ? "Add a gang type" : "Add a gang pick"
                        }
                        placeholder={
                            houses ? "Find a gang type" : "Find a pick"
                        }
                        addedLabel=""
                        save=""
                        resetForm=""
                    />
                    <FieldErrors errors={field.errors} />
                </Stack>
            );
            if (houses) return picks;
            return (
                <details
                    key={field.key}
                    open={Boolean(
                        field.selected?.length || field.errors.length,
                    )}
                >
                    <Text
                        as="summary"
                        variant="strong"
                        className="cursor-pointer py-2"
                    >
                        {field.label}
                    </Text>
                    {picks}
                </details>
            );
        }
        const common = {
            name: field.name,
            id: field.id,
            required:
                field.required ||
                field.key === "slot" ||
                field.key === "power_picklist",
        };
        const purpose = source === "fighter" ? "awakening" : "appointment";
        return (
            <Field
                key={field.key}
                label={field.label}
                htmlFor={field.id}
                errors={field.errors}
                variant={field.kind === "checkbox" ? "toggle" : "block"}
                description={field.help}
            >
                {field.kind === "select" ? (
                    <NativeSelect
                        {...common}
                        {...(field.key === "purpose"
                            ? { value: selectedPurpose ?? "" }
                            : { defaultValue: field.value })}
                        onChange={
                            field.key === "kind"
                                ? (event) => {
                                      setSource(event.target.value);
                                      setSelectedPurpose("");
                                  }
                                : field.key === "purpose"
                                  ? (event) =>
                                        setSelectedPurpose(event.target.value)
                                  : undefined
                        }
                    >
                        {field.options
                            ?.filter(
                                (option) =>
                                    field.key !== "purpose" ||
                                    !option.value ||
                                    option.value === purpose,
                            )
                            .map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                    </NativeSelect>
                ) : field.kind === "checkbox" ? (
                    <Checkbox {...common} defaultChecked={field.checked} />
                ) : field.kind === "textarea" ? (
                    <Textarea {...common} rows={4} defaultValue={field.value} />
                ) : (
                    <Input
                        {...common}
                        type={field.kind}
                        min={field.min ?? undefined}
                        max={field.max ?? undefined}
                        maxLength={field.maxLength ?? undefined}
                        defaultValue={field.value}
                    />
                )}
            </Field>
        );
    });
}

const sections = {
    formation: {
        noun: "choice",
        hint: "Use a slot granted by the alliance pick, or ask the player to choose a fighter or holding. Slot options come from its picklist.",
    },
    benefits: {
        noun: "benefit",
        hint: "Add one rule at a time. To automate a step, grant an Action from the alliance pick and link it here.",
    },
    drawbacks: {
        noun: "drawback",
        hint: "Add one rule at a time. To automate a step, grant an Action from the alliance pick and link it here.",
    },
};

export function AllianceAuthoring(props: AllianceAuthoringProps) {
    const [removing, setRemoving] = useState(false);
    const summary = useRef<HTMLDivElement>(null);
    const failed =
        props.errors.length > 0 ||
        props.fields.some((field) => field.errors.length > 0);
    useEffect(() => {
        if (!failed) return;
        summary.current?.focus({ preventScroll: true });
        summary.current?.scrollIntoView?.({ block: "start" });
    }, [failed]);
    const csrf = (
        <input
            type="hidden"
            name="csrfmiddlewaretoken"
            value={props.csrfToken}
        />
    );
    const section = props.section === "terms" ? null : sections[props.section];
    const save = props.editing
        ? "Save changes"
        : section
          ? `Add ${section.noun}`
          : "Save terms";
    return (
        <Stack spacing="spacious">
            <Stack>
                <SplitRow>
                    <InlineGroup>
                        <Text variant="supporting">
                            {props.staged ? "Staged" : "Live"}
                        </Text>
                        <form method="post" action={props.path}>
                            {csrf}
                            <Button
                                size="sm"
                                variant="text"
                                type="submit"
                                name="act"
                                value={props.staged ? "put_live" : "stage"}
                            >
                                {props.staged ? "Put live" : "Stage"}
                            </Button>
                        </form>
                    </InlineGroup>
                    <InlineGroup>
                        <ButtonLink
                            size="sm"
                            variant="text"
                            href={props.pickUrl}
                        >
                            Edit alliance pick
                        </ButtonLink>
                        {props.groupUrl && (
                            <ButtonLink
                                size="sm"
                                variant="text"
                                href={props.groupUrl}
                            >
                                Edit delegation
                            </ButtonLink>
                        )}
                    </InlineGroup>
                </SplitRow>
                <TabLinks label="Alliance terms" tabs={props.tabs} />
            </Stack>
            <div className="grid gap-8 lg:grid-cols-2">
                {section && (
                    <FormSection
                        title={props.tabs.find((tab) => tab.current)?.label}
                        description={section.hint}
                    >
                        {!props.entries.length && (
                            <Text variant="supporting">No entries yet.</Text>
                        )}
                        {props.entries.map((row) => (
                            <Stack key={row.url} spacing="compact">
                                <SplitRow>
                                    <SectionHeading level={3} variant="compact">
                                        {row.position}. {row.name}
                                    </SectionHeading>
                                    <ButtonLink
                                        variant="text"
                                        size="sm"
                                        href={row.url + "#editor"}
                                        aria-label={`Edit ${row.name}`}
                                    >
                                        Edit
                                    </ButtonLink>
                                </SplitRow>
                                {row.timing && (
                                    <Text variant="supporting">
                                        {row.timing}
                                    </Text>
                                )}
                                <Text variant="body">{row.detail}</Text>
                                {row.link && (
                                    <InlineGroup>
                                        <ButtonLink
                                            size="sm"
                                            variant="text"
                                            href={row.link}
                                        >
                                            {row.linkLabel}
                                        </ButtonLink>
                                    </InlineGroup>
                                )}
                            </Stack>
                        ))}
                    </FormSection>
                )}
                <Stack spacing="roomy">
                    <form
                        id="editor"
                        className="scroll-mt-20"
                        method="post"
                        action={props.postUrl}
                    >
                        {csrf}
                        <input type="hidden" name="act" value="save" />
                        {failed && (
                            <FieldErrorSummary
                                ref={summary}
                                className="mb-4 scroll-mt-20"
                                aria-label="Check the alliance"
                                messages={props.errors}
                            />
                        )}
                        <FormSection
                            title={
                                props.editing
                                    ? `Edit ${props.editing}`
                                    : section
                                      ? save
                                      : "Alliance terms"
                            }
                        >
                            <EditorFields fields={props.fields} />
                            <FormActions
                                submitLabel={save}
                                cancelUrl={
                                    props.editing ? props.path : undefined
                                }
                            />
                        </FormSection>
                    </form>
                    {props.editing &&
                        (removing ? (
                            <Stack
                                as="form"
                                method="post"
                                action={props.postUrl}
                            >
                                {csrf}
                                <Text variant="body">
                                    Remove {props.editing} from this alliance?
                                </Text>
                                <FormActions>
                                    <Button
                                        variant="text"
                                        onClick={() => setRemoving(false)}
                                    >
                                        Cancel
                                    </Button>
                                    <Button
                                        variant="danger"
                                        type="submit"
                                        name="act"
                                        value="remove"
                                    >
                                        Confirm removal
                                    </Button>
                                </FormActions>
                            </Stack>
                        ) : (
                            <InlineGroup>
                                <Button
                                    variant="text-danger"
                                    onClick={() => setRemoving(true)}
                                >
                                    Remove entry
                                </Button>
                            </InlineGroup>
                        ))}
                </Stack>
                {props.publication && (
                    <FormSection
                        title="Publishing"
                        description={
                            (props.groupUrl
                                ? "Put the delegation live first, then these terms. "
                                : "Put these terms live first. ") +
                            "Release the picklist entry and the offer when you’re ready for players to form this alliance."
                        }
                    >
                        {props.publication.rows.map((row) => (
                            <Stack key={row.url} spacing="compact">
                                <SplitRow>
                                    <Text variant="strong">{row.label}</Text>
                                    <Text variant="supporting">
                                        {row.status}
                                    </Text>
                                </SplitRow>
                                <SplitRow>
                                    <ButtonLink
                                        variant="text"
                                        size="sm"
                                        href={row.url}
                                    >
                                        {row.name}
                                    </ButtonLink>
                                    {row.release && (
                                        <form method="post" action={props.path}>
                                            {csrf}
                                            <input
                                                type="hidden"
                                                name="member"
                                                value={row.release}
                                            />
                                            <Button
                                                variant="ghost"
                                                size="sm"
                                                type="submit"
                                                name="act"
                                                value="release_member"
                                            >
                                                Put entry live
                                            </Button>
                                        </form>
                                    )}
                                </SplitRow>
                            </Stack>
                        ))}
                        {!props.publication.hasList ? (
                            <Text variant="supporting">
                                Add this pick to a picklist in the library.
                            </Text>
                        ) : !props.publication.hasOffer ? (
                            <Text variant="supporting">
                                Add an alliance offer using a slot with this
                                picklist.
                            </Text>
                        ) : null}
                    </FormSection>
                )}
            </div>
        </Stack>
    );
}
