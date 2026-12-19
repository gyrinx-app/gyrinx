import { type MouseEvent, type Ref } from "react";
import {
    Alert,
    Field,
    FormSection,
    Input,
    PageFrame,
    Stack,
    Text,
    type useWorkflowForm,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { Trail } from "./CardList";
import { EquipmentFields } from "./EquipmentFields";
import { CardPreview, type useCardPreview } from "./CardPreview";
import { selectionNames, type CardsPage, type Task } from "./cards";

export function CardEditor({
    page,
    task,
    heading,
    form,
    name,
    last,
    selected,
    changeName,
    changeSelection,
    close,
    back,
    save,
    fresh,
    review,
    labels,
    preview,
}: {
    page: CardsPage;
    task: Task;
    heading: Ref<HTMLHeadingElement>;
    form: Omit<ReturnType<typeof useWorkflowForm>, "setValues">;
    preview: ReturnType<typeof useCardPreview>;
    name: string;
    last: boolean;
    selected: string[];
    changeName: (value: string) => void;
    changeSelection: (ids: string[]) => void;
    close: () => void;
    back: (event: MouseEvent) => void;
    save: () => void;
    fresh: CardsPage | null;
    review: () => void;
    labels?: URLSearchParams;
}) {
    const removing = task.action === "remove";
    const retry = form.uncertain && !form.conflicted;
    const saved = fresh?.cards.find((row) => row.id === task.current);
    const gone = fresh && task.current && !saved;
    const submit = gone
        ? "Back to model cards"
        : form.conflicted
          ? "Review changes"
          : retry
            ? "Retry save"
            : removing
              ? "Remove model card"
              : "Save model card";
    const showDetails = !!fresh || retry;
    const current = page.cards.find((row) => row.id === task.current);
    return (
        <PageFrame
            title={
                removing ? (
                    <>
                        Remove{" "}
                        <span className="[overflow-wrap:anywhere]">{name}</span>
                        ?
                    </>
                ) : task.action === "create" ? (
                    "Add model card"
                ) : (
                    "Edit model card"
                )
            }
            headingRef={heading}
            breadcrumb={
                <Trail page={page} action={task.action} onClose={back} />
            }
            lead={
                removing
                    ? undefined
                    : "The model keeps all its equipment. Ammunition and accessories follow their weapon."
            }
        >
            <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
                <Stack
                    as="form"
                    spacing="generous"
                    noValidate
                    method="post"
                    action={page.href}
                    aria-busy={form.pending}
                    onSubmit={(event) => {
                        event.preventDefault();
                        save();
                    }}
                >
                    {showDetails && (
                        <Alert
                            tone="warning"
                            dismissible={false}
                            title={removing ? "Removal request" : "Your draft"}
                        >
                            <Stack spacing="compact">
                                <Text
                                    variant="small"
                                    className="[overflow-wrap:anywhere]"
                                >
                                    {name || "Untitled card"} ·{" "}
                                    {selectionNames(
                                        selected,
                                        page.equipment,
                                        labels,
                                    )}
                                </Text>
                                {saved?.id && (
                                    <Text
                                        variant="small"
                                        className="[overflow-wrap:anywhere]"
                                    >
                                        Saved card · {saved.name} ·{" "}
                                        {selectionNames(
                                            saved.selected,
                                            fresh!.equipment,
                                        )}
                                    </Text>
                                )}
                                {fresh &&
                                    !removing &&
                                    fresh.equipmentRevision !==
                                        page.equipmentRevision && (
                                        <Text variant="small">
                                            Available now ·{" "}
                                            {selectionNames(
                                                fresh.equipment.map(
                                                    (item) => item.id,
                                                ),
                                                fresh.equipment,
                                            )}
                                        </Text>
                                    )}
                                {gone && (
                                    <Text variant="small">
                                        This card has been removed.
                                    </Text>
                                )}
                            </Stack>
                        </Alert>
                    )}
                    {removing ? (
                        <FormSection boxed title="What changes">
                            <Text variant="body">
                                The model keeps all its equipment. Saved crews
                                keep the card they selected.
                            </Text>
                            {last && (
                                <Text variant="supporting">
                                    Only the All equipment card will remain.
                                </Text>
                            )}
                        </FormSection>
                    ) : (
                        <>
                            <FormSection boxed>
                                <Field
                                    htmlFor="model-card-name"
                                    label="Card name *"
                                    errors={form.errors.name}
                                >
                                    <Input
                                        name="name"
                                        id="model-card-name"
                                        placeholder="Long range"
                                        maxLength={200}
                                        autoComplete="off"
                                        required
                                        disabled={form.frozen}
                                        value={name}
                                        onChange={(event) =>
                                            changeName(event.target.value)
                                        }
                                    />
                                </Field>
                            </FormSection>
                            <EquipmentFields
                                equipment={page.equipment}
                                selected={selected}
                                onChange={changeSelection}
                                frozen={form.frozen}
                                errors={form.errors.assignments}
                                rating={
                                    showDetails
                                        ? undefined
                                        : preview.result?.card
                                          ? "Card rating · " +
                                            preview.result.card.rating +
                                            "¢"
                                          : preview.result?.error
                                            ? "Preview unavailable"
                                            : "Updating rating…"
                                }
                            />
                        </>
                    )}
                    <CommandActions
                        cancelUrl=""
                        onDismiss={retry || gone ? undefined : close}
                        submitLabel={submit}
                        variant={
                            removing && !form.conflicted ? "danger" : "success"
                        }
                        workflow={form}
                        inlineFields={removing ? [] : ["name", "assignments"]}
                        onReview={form.conflicted ? review : undefined}
                    />
                </Stack>
                {showDetails ? (
                    saved?.id && (
                        <CardPreview
                            page={fresh!}
                            title="Saved card"
                            preview={{
                                ...preview,
                                result: { key: saved.id, card: saved.card },
                            }}
                        />
                    )
                ) : removing && current ? (
                    <CardPreview
                        page={page}
                        title="Card to remove"
                        preview={{
                            ...preview,
                            result: { key: current.id, card: current.card },
                        }}
                    />
                ) : (
                    <CardPreview
                        page={page}
                        title="Preview"
                        preview={preview}
                    />
                )}
            </div>
        </PageFrame>
    );
}
