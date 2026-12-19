import {
    type FormEvent,
    type MouseEvent,
    useLayoutEffect,
    useRef,
    useState,
} from "react";

import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Checkbox,
    Field,
    FieldErrorSummary,
    FormActions,
    FormSection,
    InlineGroup,
    Input,
    RadioGroup,
    RadioOption,
    FieldErrors,
    Stack,
    Text,
    UserLink,
    WorkflowPage,
} from "../../ui";
import { PrintPicker } from "./PrintPicker";
import type {
    Draft,
    Editor,
    PrintSetupProps,
    SavedSetup,
    Values,
} from "./types";
import { usePrintSetup } from "./usePrintSetup";

export function PrintPage(initial: PrintSetupProps) {
    const [drafts] = useState(() => new Map<string, Draft>());
    const [visit, setVisit] = useState({
        page: initial,
        focus: false,
        serial: 0,
    });
    return (
        <PrintSetup
            key={visit.serial}
            initial={visit.page}
            drafts={drafts}
            focusEditor={visit.focus}
            open={(page, focus) =>
                setVisit({ page, focus, serial: visit.serial + 1 })
            }
        />
    );
}

function details(row: SavedSetup) {
    const parts = [
        row.count === 1 ? "1 model" : row.count + " models",
        row.orientation === "landscape" ? "Landscape" : "Portrait",
    ];
    if (!row.header) parts.push("No header");
    if (!row.stash) parts.push("No stash");
    if (!row.notes) parts.push("No notes or pictures");
    return parts.join(" · ");
}

const options = [
    ["include_header", "Include the gang header"],
    ["include_stash", "Include the stash"],
    ["include_notes", "Include notes, pictures and space to write"],
] as const;

type Controller = ReturnType<typeof usePrintSetup>;

function SavedSetups({ page, form, reading, load, readError }: Controller) {
    function visit(event: MouseEvent<HTMLAnchorElement>, href: string) {
        if (
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        event.preventDefault();
        if (!form.frozen) void load(href);
    }

    return (
        <>
            {page.saved.length > 0 && (
                <FormSection title="Saved setups" boxed>
                    {page.saved.map((row) => (
                        <div
                            key={row.id}
                            className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1"
                        >
                            <Text variant="body" className="wrap-anywhere">
                                {row.name}
                            </Text>
                            <div className="sm:row-span-2">
                                <InlineGroup>
                                    {page.canSave && (
                                        <ButtonLink
                                            size="sm"
                                            href={row.href}
                                            onClick={(event) =>
                                                visit(event, row.href)
                                            }
                                            busy={reading === row.href}
                                            aria-disabled={form.frozen}
                                            aria-current={
                                                row.id === page.config
                                                    ? "page"
                                                    : undefined
                                            }
                                            aria-label={"Edit " + row.name}
                                        >
                                            Edit
                                        </ButtonLink>
                                    )}
                                    <ButtonLink
                                        size="sm"
                                        variant="primary"
                                        href={row.printHref}
                                        aria-label={"Print " + row.name}
                                    >
                                        Print
                                    </ButtonLink>
                                </InlineGroup>
                            </div>
                            <Text
                                variant="muted"
                                className="col-span-2 sm:col-span-1"
                            >
                                {details(row)}
                            </Text>
                        </div>
                    ))}
                    {page.canSave && page.config && (
                        <ButtonLink
                            href={page.here}
                            size="sm"
                            busy={reading === page.here}
                            aria-disabled={form.frozen}
                            onClick={(event) => visit(event, page.here)}
                        >
                            New setup
                        </ButtonLink>
                    )}
                </FormSection>
            )}
            {readError && !form.conflicted && (
                <FieldErrorSummary aria-label="Could not load setup">
                    <InlineGroup>
                        <Text variant="body">
                            Could not load the setup. Your choices are still
                            here.
                        </Text>
                        <Button onClick={() => void load(readError)}>
                            Try again
                        </Button>
                    </InlineGroup>
                </FieldErrorSummary>
            )}
        </>
    );
}

function SetupActions({
    page,
    form,
    reading,
    submitting,
    load,
    review,
    readError,
    saveButton,
}: Controller) {
    const disabled = !!reading || form.frozen;
    const otherErrors = Object.entries(form.errors)
        .filter(([key]) => key !== "name" && key !== "orientation")
        .flatMap(([, messages]) => messages);
    const hasNotice = !!form.notice || otherErrors.length > 0;

    return (
        <Stack spacing="compact">
            {hasNotice && (
                <FieldErrorSummary
                    aria-label="Print setup issues"
                    ref={form.summary}
                    messages={[otherErrors, form.notice ? [form.notice] : []]}
                />
            )}
            {readError && form.conflicted && (
                <FieldErrorSummary
                    aria-label="Could not review setup"
                    messages={[["Could not load the setup. Try again."]]}
                />
            )}
            <FormActions
                issueCount={
                    (form.errors.name?.length ?? 0) +
                    (form.errors.orientation?.length ?? 0)
                }
                issueRef={hasNotice ? undefined : form.summary}
            >
                <ButtonLink variant="ghost" href={page.gangHref}>
                    Cancel
                </ButtonLink>
                {form.conflicted ? (
                    <Button
                        variant="primary"
                        busy={reading === review}
                        disabled={!!reading}
                        onClick={() => void load(review, "review")}
                    >
                        Review saved setup
                    </Button>
                ) : form.uncertain ? (
                    <Button
                        type="submit"
                        variant="primary"
                        busy={form.pending}
                        disabled={form.pending}
                    >
                        Retry save
                    </Button>
                ) : (
                    <>
                        {page.canSave && (
                            <Button
                                type="submit"
                                name="intent"
                                value="save"
                                ref={saveButton}
                                disabled={disabled}
                                busy={form.pending && submitting === "save"}
                            >
                                Save setup
                            </Button>
                        )}
                        <Button
                            type="submit"
                            name="intent"
                            value="print"
                            variant="primary"
                            disabled={disabled}
                            busy={form.pending && submitting === "print"}
                        >
                            Print
                        </Button>
                    </>
                )}
            </FormActions>
        </Stack>
    );
}

export function PrintSetup(editor: Editor) {
    const controller = usePrintSetup(editor);
    const { page, draft, form, edit, save, load, review, reading } = controller;
    const { values } = draft;
    const { initialFocus } = editor.initial;
    const fields = useRef<HTMLFieldSetElement>(null);
    const name = useRef<HTMLInputElement>(null);
    const disabled = !!reading || form.frozen;
    const selected = page.saved.find((row) => row.id === page.config);
    useLayoutEffect(() => {
        if (form.recovered) return;
        if (editor.focusEditor) {
            name.current?.focus();
            return;
        }
        if (!initialFocus) return;
        const target = Array.from(
            fields.current?.querySelectorAll("input") ?? [],
        ).find(
            (input) =>
                input.name === initialFocus.name &&
                input.value === initialFocus.value,
        );
        target?.focus({ preventScroll: true });
        if (target && initialFocus.start !== null)
            target.setSelectionRange(initialFocus.start, initialFocus.end);
    }, [initialFocus, editor.focusEditor, form.recovered]);

    function change(patch: Partial<Values>) {
        if (patch.orientation) form.clearFieldError("orientation");
        edit({ values: { ...values, ...patch } });
    }
    function submit(event: FormEvent<HTMLFormElement>) {
        if (!page.canSave) return;
        event.preventDefault();
        const trigger = (event.nativeEvent as SubmitEvent).submitter;
        save(trigger?.getAttribute("value") === "print" ? "print" : "save");
    }

    return (
        <WorkflowPage
            title={"Print " + page.gangName}
            lead={page.lead}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(page.owner
                            ? [{ label: <UserLink {...page.owner} /> }]
                            : []),
                        { label: page.gangName, href: page.gangHref },
                        { label: "Print" },
                    ]}
                />
            }
            method={page.canSave ? "post" : "get"}
            action={page.canSave ? page.here : page.printHref}
            onSubmit={submit}
            footer={<SetupActions {...controller} />}
        >
            <SavedSetups {...controller} />
            <Stack
                as="fieldset"
                ref={fields}
                disabled={disabled}
                spacing="roomy"
            >
                {!page.canSave && <input type="hidden" name="pick" value="1" />}
                <FormSection
                    title={
                        selected
                            ? (page.canSave ? "Edit " : "") + selected.name
                            : page.saved.length && page.canSave
                              ? "New setup"
                              : "Setup"
                    }
                    boxed
                >
                    {page.canSave && (
                        <Field
                            label="Setup name"
                            htmlFor="print-name"
                            errors={form.errors.name}
                            description={
                                selected
                                    ? "Enter a different name to save a copy."
                                    : "Leave blank to print once."
                            }
                        >
                            <Input
                                id="print-name"
                                ref={name}
                                name="name"
                                autoComplete="off"
                                value={values.setup_name}
                                onChange={(event) =>
                                    change({ setup_name: event.target.value })
                                }
                            />
                        </Field>
                    )}
                    {review && !form.conflicted && (
                        <Button
                            variant="text"
                            size="sm"
                            onClick={() => void load(review, "review")}
                            disabled={!!reading}
                            busy={reading === review}
                        >
                            Open saved setup
                        </Button>
                    )}
                    <Stack spacing="compact">
                        {options.map(([key, label]) => (
                            <label key={key} className="flex items-start gap-2">
                                <Checkbox
                                    name={key}
                                    checked={values[key]}
                                    onChange={(event) =>
                                        change({ [key]: event.target.checked })
                                    }
                                />
                                <Text as="span" variant="body">
                                    {label}
                                </Text>
                            </label>
                        ))}
                    </Stack>
                    <RadioGroup legend="Paper">
                        <RadioOption
                            name="orientation"
                            label="Portrait, two cards across"
                            value="portrait"
                            checked={values.orientation === "portrait"}
                            onChange={() => change({ orientation: "portrait" })}
                        />
                        <RadioOption
                            name="orientation"
                            label="Landscape, three cards across"
                            value="landscape"
                            checked={values.orientation === "landscape"}
                            onChange={() =>
                                change({ orientation: "landscape" })
                            }
                        />
                    </RadioGroup>
                    {form.errors.orientation?.length > 0 && (
                        <FieldErrors errors={form.errors.orientation} />
                    )}
                </FormSection>
                <FormSection
                    title="Models"
                    description="Choose which models get a card and which weapons appear on each card."
                    boxed
                >
                    <PrintPicker
                        marker={page.marker}
                        slotBudget={page.slotBudget}
                        models={draft.models}
                        focus={page.focus}
                        picked={draft.picked}
                        onChange={(picked) => edit({ picked })}
                    />
                </FormSection>
            </Stack>
        </WorkflowPage>
    );
}
