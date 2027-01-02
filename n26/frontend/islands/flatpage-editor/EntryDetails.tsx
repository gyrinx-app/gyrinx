import { type ComponentProps, useState } from "react";
import {
    Alert,
    Badge,
    Button,
    DateInput,
    Dialog,
    Field,
    FormActions,
    InlineGroup,
    Input,
    NativeSelect,
    Stack,
    Text,
    TickList,
    TickListGroup,
    TickListOption,
    Toggle,
} from "../../ui";
import type { EntryDetails, ChangelogOptions } from "./draftClient";
import type { PageDraft } from "./usePageDraft";

type Props = { draft: PageDraft };
const dateFormat = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeZone: "UTC",
});

export function EntrySummary({
    draft,
    publishing = false,
}: Props & { publishing?: boolean }) {
    const {
        details,
        props: { changelog },
    } = draft;
    if (!details || !changelog) return null;
    const tags = changelog.tags.filter((tag) => details.tags.includes(tag.id));
    const dashboard = tags.some((tag) => tag.name.toLowerCase() === "n26");
    return (
        <Stack spacing="tight">
            <InlineGroup>
                <Text variant="supporting">
                    {details.date
                        ? dateFormat.format(new Date(details.date))
                        : "Add a date before publishing."}
                </Text>
                {tags.map((tag) => (
                    <Badge
                        key={tag.id}
                        color="ink"
                        className="max-w-full wrap-anywhere"
                    >
                        {tag.name}
                    </Badge>
                ))}
                {details.flairs.map(
                    (item, i) =>
                        item.active &&
                        item.text.trim() && (
                            <span
                                key={i}
                                className={
                                    item.pulse
                                        ? "n26-changelog-flair-pulse"
                                        : undefined
                                }
                            >
                                <Badge
                                    color={
                                        item.colour === "default"
                                            ? "ink"
                                            : (item.colour as ComponentProps<
                                                  typeof Badge
                                              >["color"])
                                    }
                                >
                                    {item.text}
                                </Badge>
                            </span>
                        ),
                )}
                {!publishing && !draft.locked && (
                    <Button
                        size="sm"
                        variant="ghost"
                        disabled={draft.pending || draft.saving}
                        onClick={() => draft.open("details")}
                    >
                        Edit details
                    </Button>
                )}
            </InlineGroup>
            {details.tags.length !== tags.length && (
                <Alert tone="warning" dismissible={false}>
                    A tag is no longer available. Update the entry details
                    before publishing.
                </Alert>
            )}
            {publishing && (
                <Text variant="body">
                    This entry goes live immediately in the public changelog.{" "}
                    {dashboard
                        ? "The N26 dashboard shows the latest entries tagged N26."
                        : "Only entries tagged N26 appear on the N26 dashboard."}
                </Text>
            )}
        </Stack>
    );
}

type Flair = EntryDetails["flairs"][number];

function FlairSettings({
    flair,
    number,
    colours,
    update,
}: {
    flair: Flair;
    number: number;
    colours: ChangelogOptions["colours"];
    update: (change: Partial<Flair>) => void;
}) {
    const id = "entry-flair-" + number;
    return (
        <Stack spacing="compact">
            <Toggle
                label={"Show flair " + number}
                checked={flair.active}
                onCheckedChange={(active) => update({ active })}
            />
            {flair.active && (
                <>
                    <Field
                        label={"Flair " + number + " text"}
                        htmlFor={id}
                        description="Leave blank to hide this flair."
                    >
                        <Input
                            id={id}
                            maxLength={20}
                            value={flair.text}
                            onChange={(e) => update({ text: e.target.value })}
                        />
                    </Field>
                    <Field
                        label={"Flair " + number + " colour"}
                        htmlFor={id + "-colour"}
                    >
                        <NativeSelect
                            id={id + "-colour"}
                            value={flair.colour}
                            onChange={(e) => update({ colour: e.target.value })}
                        >
                            {colours.map((c) => (
                                <option key={c.value} value={c.value}>
                                    {c.label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                    <Toggle
                        label={"Pulse flair " + number}
                        checked={flair.pulse}
                        onCheckedChange={(pulse) => update({ pulse })}
                    />
                </>
            )}
        </Stack>
    );
}

export function EntryDialog({ draft }: Props) {
    const [value, set] = useState(draft.details);
    const {
        props: { changelog },
        open,
    } = draft;
    if (!value || !changelog) return null;
    const available = value.tags.filter((id) =>
        changelog.tags.some((tag) => tag.id === id),
    );
    const missing = available.length !== value.tags.length;
    return (
        <Dialog
            title="Entry details"
            closeLabel="Close"
            onDismiss={() => open()}
            onSubmit={(event) => {
                event.preventDefault();
                if (missing) return;
                draft.setDetails(value);
                open();
            }}
            footer={
                <FormActions>
                    <Button variant="ghost" onClick={() => open()}>
                        Cancel
                    </Button>
                    <Button type="submit" variant="success" disabled={missing}>
                        Apply
                    </Button>
                </FormActions>
            }
        >
            <Field
                label="Release date"
                htmlFor="entry-date"
                description="Use the day the change shipped. Publishing always takes effect immediately."
            >
                <DateInput
                    id="entry-date"
                    value={value.date}
                    onValueChange={(date) => set({ ...value, date })}
                />
            </Field>
            {missing && (
                <Alert tone="warning" dismissible={false}>
                    A selected tag is no longer available.{" "}
                    <Button
                        size="sm"
                        onClick={() => set({ ...value, tags: available })}
                    >
                        Remove unavailable tags
                    </Button>
                </Alert>
            )}
            {changelog.tags.length > 0 && (
                <TickList>
                    <TickListGroup name="Tags">
                        {changelog.tags.map(({ id, name }) => (
                            <TickListOption
                                key={id}
                                name="tags"
                                value={id}
                                label={name}
                                checked={value.tags.includes(id)}
                                onChange={(checked) =>
                                    set({
                                        ...value,
                                        tags: checked
                                            ? [...value.tags, id]
                                            : value.tags.filter(
                                                  (t) => t !== id,
                                              ),
                                    })
                                }
                            />
                        ))}
                    </TickListGroup>
                </TickList>
            )}
            <Text variant="supporting">
                Flairs are short labels beside the title in the changelog
                sidebar and on the homepage.
            </Text>
            {value.flairs.map((flair, index) => (
                <FlairSettings
                    key={index}
                    number={index + 1}
                    flair={flair}
                    colours={changelog.colours}
                    update={(patch) =>
                        set({
                            ...value,
                            flairs: value.flairs.map((item, i) =>
                                i === index ? { ...item, ...patch } : item,
                            ),
                        })
                    }
                />
            ))}
        </Dialog>
    );
}
