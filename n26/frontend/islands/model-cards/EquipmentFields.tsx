import {
    Button,
    Checkbox,
    FieldErrors,
    FormSection,
    HelpPopover,
    InlineGroup,
    SectionHeading,
    SplitRow,
    Stack,
    StatusText,
    Text,
} from "../../ui";
import type { Gear } from "./cards";

export function EquipmentFields({
    equipment,
    selected,
    onChange,
    frozen,
    errors,
    rating,
}: {
    equipment: Gear[];
    selected: string[];
    onChange: (ids: string[]) => void;
    frozen: boolean;
    errors?: string[];
    rating?: string;
}) {
    const errorId = errors?.length ? "equipment-errors" : undefined;
    return (
        <FormSection boxed>
            <Stack spacing="compact">
                <SplitRow>
                    <InlineGroup>
                        <SectionHeading level={2}>Equipment</SectionHeading>
                        <HelpPopover label="How equipment affects this card">
                            <Text variant="small">
                                The model keeps equipment you leave off the
                                card. Only the equipment you select counts
                                towards the card’s rating. XP and status are
                                shared across all its cards.
                            </Text>
                        </HelpPopover>
                    </InlineGroup>
                    {equipment.length > 0 && (
                        <InlineGroup>
                            <Button
                                size="sm"
                                variant="text"
                                disabled={
                                    frozen ||
                                    selected.length === equipment.length
                                }
                                onClick={() =>
                                    onChange(equipment.map((item) => item.id))
                                }
                            >
                                Select all
                            </Button>
                            <Button
                                size="sm"
                                variant="text"
                                disabled={frozen || selected.length === 0}
                                onClick={() => onChange([])}
                            >
                                Clear
                            </Button>
                        </InlineGroup>
                    )}
                </SplitRow>
                {equipment.length ? (
                    <fieldset
                        disabled={frozen}
                        aria-label="Equipment"
                        aria-invalid={errorId ? true : undefined}
                        aria-describedby={errorId}
                    >
                        {equipment.map(({ id, name }) => (
                            <label
                                key={id}
                                className="flex min-h-11 cursor-pointer items-center gap-3"
                            >
                                <Checkbox
                                    name="assignments"
                                    value={id}
                                    checked={selected.includes(id)}
                                    aria-invalid={errorId ? true : undefined}
                                    aria-describedby={errorId}
                                    onChange={(event) =>
                                        onChange(
                                            event.target.checked
                                                ? [...selected, id]
                                                : selected.filter(
                                                      (item) => item !== id,
                                                  ),
                                        )
                                    }
                                />
                                <span className="[overflow-wrap:anywhere]">
                                    {name}
                                </span>
                            </label>
                        ))}
                    </fieldset>
                ) : (
                    <Text variant="supporting">
                        This model has no weapons or wargear to choose from.
                    </Text>
                )}
                {errors?.length ? (
                    <FieldErrors id={errorId} errors={errors} />
                ) : null}
                {rating && (
                    <SplitRow>
                        <Text variant="supporting">
                            {selected.length} of {equipment.length} selected
                        </Text>
                        <StatusText variant="strong" className="lg:sr-only">
                            {rating}
                        </StatusText>
                    </SplitRow>
                )}
            </Stack>
        </FormSection>
    );
}
