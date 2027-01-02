import {
    type CSSProperties,
    createContext,
    createElement,
    useContext,
    useEffect,
    useId,
    useLayoutEffect,
    useRef,
    useState,
    type ComponentProps,
    type ReactNode,
    type Ref,
} from "react";
import { createPortal } from "react-dom";
import cotton from "../generated/cotton.json";
import { useBusyControl } from "./Busy";
import { ModelScreenTabs, type ModelScreenTab } from "./ModelScreenTabs";
import { Button, ButtonLink } from "./Button";
import { PageHeader } from "./PageHeader";
export { BusyControlScope, Spinner } from "./Busy";
export { FlowProgress, type FlowStep } from "./FlowProgress";
export { PageHeader, type PageHeaderProps } from "./PageHeader";

/** Confirm an in-place save through the page shell’s toast container. */
export function showSuccessToast(
    message: string,
    position?: "top-right" | "bottom-right",
) {
    window.dispatchEvent(
        new CustomEvent("toast", {
            detail: {
                message,
                variant: "success",
                duration: 4000,
                ...(position && { position }),
            },
        }),
    );
}

/** A native modal using Cotton styles and React lifecycle handling. */
export function Dialog({
    title,
    headerAction,
    lead,
    closeLabel,
    children,
    onDismiss,
    onSubmit,
    pending = false,
    returnFocusId,
    footer,
    formProps,
}: {
    title: string;
    lead?: string;
    headerAction?: ReactNode;
    /** Accessible name and tooltip for an optional close button in the header. */
    closeLabel?: string;
    children: ReactNode;
    onDismiss: () => void;
    onSubmit: ComponentProps<"form">["onSubmit"];
    pending?: boolean;
    returnFocusId?: string;
    /** Keep form actions visible as a long dialog scrolls. */
    footer?: ReactNode;
    formProps?: Omit<
        ComponentProps<"form">,
        "children" | "onSubmit" | "className"
    >;
}) {
    const ref = useRef<HTMLDialogElement>(null);
    const previous = useRef(document.activeElement);
    const titleId = useId();
    useEffect(() => {
        const dialog = ref.current!;
        dialog.showModal();
        return () => {
            dialog.close();
            const target =
                (returnFocusId
                    ? document.getElementById(returnFocusId)
                    : null) ?? previous.current;
            if (target instanceof HTMLElement && target.isConnected)
                target.focus();
        };
    }, [returnFocusId]);
    const heading = (
        <h2 id={titleId} className={cotton.dialog.title}>
            {title}
        </h2>
    );
    const body = (
        <>
            <div className={cotton.dialog.header}>
                {closeLabel && (
                    <div className="float-right -mt-1 -mr-1 ml-2">
                        <Button
                            size="sm"
                            compact
                            variant="ghost"
                            aria-label={closeLabel}
                            title={closeLabel}
                            disabled={pending}
                            onClick={onDismiss}
                        >
                            <Icon name="x" />
                        </Button>
                    </div>
                )}
                {headerAction ? (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        {heading}
                        {headerAction}
                    </div>
                ) : (
                    heading
                )}
                {lead && <p className={cotton.dialog.lead}>{lead}</p>}
            </div>
            {children}
        </>
    );
    return createPortal(
        <dialog
            ref={ref}
            aria-labelledby={titleId}
            className={
                footer
                    ? `${cotton.dialog.root} @container/dialog`
                    : cotton.dialog.root
            }
            onCancel={(event) => {
                // A native file picker also bubbles cancel through its form.
                if (event.target !== event.currentTarget) return;
                event.preventDefault();
                if (!pending) onDismiss();
            }}
        >
            <form
                {...formProps}
                onSubmit={onSubmit}
                data-busy="off"
                className={
                    footer
                        ? cotton.dialog.form +
                          " flex max-h-[calc(100dvh-3rem)] flex-col @max-[15rem]/dialog:p-3!"
                        : cotton.dialog.form
                }
                aria-busy={pending}
            >
                {footer ? (
                    <>
                        <div className="-mx-1 has-[fieldset]:min-h-[min(12rem,50dvh)] space-y-5 overflow-y-auto p-1 [&_fieldset]:min-w-0 @max-[15rem]/dialog:[&_.n26-form-section-card]:p-2!">
                            {body}
                        </div>
                        <div className="shrink-0">{footer}</div>
                    </>
                ) : (
                    body
                )}
            </form>
        </dialog>,
        document.body,
    );
}

export {
    Button,
    ButtonLink,
    SaveOnEnter,
    type ButtonLinkVariant,
    type ButtonLinkSize,
} from "./Button";

type FormActionsCancel =
    | {
          cancelUrl?: string;
          onCancel?: never;
          cancelLabel?: string;
      }
    | {
          onCancel: () => void;
          cancelUrl?: never;
          cancelLabel?: string;
      };

type FormActionsProps = {
    className?: string;
    issueCount?: number;
    issueRef?: ComponentProps<"div">["ref"];
} & (
    | ({
          submitLabel: string;
          pending?: boolean;
          pendingLabel?: string;
          submitVariant?: ComponentProps<typeof Button>["variant"];
          submitDisabled?: boolean;
          secondary?: ReactNode;
          children?: never;
      } & FormActionsCancel)
    | {
          children: ReactNode;
          submitLabel?: never;
          cancelUrl?: never;
          onCancel?: never;
          cancelLabel?: never;
          pending?: never;
          pendingLabel?: never;
          submitVariant?: never;
          submitDisabled?: never;
          secondary?: never;
      }
);

/** Finish a form with Cancel, one optional secondary action, and submit. Supply children for custom actions. */
export function FormActions({
    issueCount = 0,
    issueRef,
    children,
    className = "",
    submitLabel,
    cancelUrl,
    onCancel,
    cancelLabel = "Cancel",
    pending = false,
    pendingLabel,
    submitVariant = "success",
    submitDisabled = false,
    secondary,
}: FormActionsProps) {
    return (
        <div className={`${cotton.formActions} ${className}`}>
            {issueCount > 0 && (
                <FieldErrorSummary
                    ref={issueRef}
                    aria-label="Form issues"
                    className={cotton.field.error}
                >
                    Please fix {issueCount}{" "}
                    {issueCount === 1 ? "issue" : "issues"} in the form.
                </FieldErrorSummary>
            )}
            {submitLabel !== undefined ? (
                <>
                    {onCancel ? (
                        <Button
                            type="button"
                            variant="ghost"
                            disabled={pending}
                            onClick={onCancel}
                        >
                            {cancelLabel}
                        </Button>
                    ) : (
                        cancelUrl && (
                            <ButtonLink href={cancelUrl} variant="ghost">
                                {cancelLabel}
                            </ButtonLink>
                        )
                    )}
                    {secondary}
                    <Button
                        type="submit"
                        variant={submitVariant}
                        busy={pending}
                        disabled={pending || submitDisabled}
                    >
                        {pending && pendingLabel ? pendingLabel : submitLabel}
                    </Button>
                </>
            ) : (
                children
            )}
        </div>
    );
}

export interface RatingReceiptProps {
    defaultRating: number;
    overrideDelta: number;
    contributions: Array<{ label: string; rating: number }>;
    total: number;
}

export function RatingReceipt({
    defaultRating,
    overrideDelta,
    contributions,
    total,
}: RatingReceiptProps) {
    const recipe = cotton.ratingReceipt;
    const lines = [
        { label: "Default base rating", display: `${defaultRating}¢` },
        ...(overrideDelta
            ? [
                  {
                      label: "Base rating override",
                      display: `${overrideDelta > 0 ? "+" : ""}${overrideDelta}¢`,
                  },
              ]
            : []),
        ...contributions.map(({ label, rating }) => ({
            label,
            display: `${rating > 0 ? "+" : ""}${rating}¢`,
        })),
    ];
    return (
        <dl className={recipe[0]}>
            {lines.map(({ label, display }) => (
                <div key={label} className={recipe[1]}>
                    <dt className={recipe[2]}>{label}</dt>
                    <dd className={recipe[3]}>{display}</dd>
                </div>
            ))}
            <div className={recipe[4]}>
                <dt className={recipe[5]}>Total rating</dt>
                <dd className={recipe[6]}>{total}¢</dd>
            </div>
        </dl>
    );
}

export function RatingBaseline({ rating }: { rating: number }) {
    return (
        <div className={cotton.ratingBaseline[0]}>
            <span className={cotton.ratingBaseline[1]}>
                Without an override
            </span>
            <span className={cotton.ratingBaseline[2]}>{rating}¢</span>
        </div>
    );
}

const FieldContext = createContext<{
    id: string;
    errorId?: string;
    descriptionId?: string;
} | null>(null);

function useFieldControl(id?: string, describedBy?: string) {
    const field = useContext(FieldContext);
    const controlId = id ?? field?.id;
    const owned = field !== null && field.id === controlId ? field : undefined;
    return {
        id: controlId,
        errorId: owned?.errorId,
        describedBy:
            [describedBy, owned?.descriptionId, owned?.errorId]
                .filter(Boolean)
                .join(" ") || undefined,
    };
}

/** Validation errors styled with the c-ui.error recipe. */
export function FieldErrors({ id, errors }: { id?: string; errors: string[] }) {
    return (
        <div id={id}>
            {errors.map((error, index) => (
                <div key={index} className={cotton.field.error}>
                    {error}
                </div>
            ))}
        </div>
    );
}

type FieldErrorSummaryProps = ComponentProps<"div"> & {
    "aria-label": string;
} & (
        | { messages: (string | string[] | undefined)[]; children?: never }
        | { messages?: never; children?: ReactNode }
    );

/**
 * Mount on a failed save and pass the workflow's summary ref for focus.
 * List form errors, hidden-field errors and notices in reading order.
 * An empty list directs the player to the inline errors. Use children for custom content.
 */
export function FieldErrorSummary({
    messages,
    children,
    ...props
}: FieldErrorSummaryProps) {
    const errors = messages?.flatMap((group) => group || []);
    return (
        <div {...props} role="alert" tabIndex={-1}>
            {errors === undefined ? (
                children
            ) : errors.length ? (
                <FieldErrors errors={errors} />
            ) : (
                <p>Check the highlighted fields.</p>
            )}
        </div>
    );
}

/** Field help for a control that supplies its own label. */
export function FieldDescription({
    id,
    children,
}: {
    id: string;
    children: ReactNode;
}) {
    return (
        <div id={id} className={cotton.field.description}>
            {children}
        </div>
    );
}

/**
 * A labelled control. In the block variant, `descriptionPlacement="before"`
 * matches a Cotton field's `description` slot; the default matches
 * `description_trailing`. The toggle variant always draws it after.
 */
export function Field({
    label,
    htmlFor,
    errors = [],
    description,
    descriptionPlacement = "after",
    variant = "block",
    children,
}: {
    label: string;
    htmlFor: string;
    errors?: string[];
    description?: ReactNode;
    descriptionPlacement?: "before" | "after";
    variant?: "block" | "toggle";
    children: ReactNode;
}) {
    const id = useId();
    const errorId = errors.length ? `${id}-errors` : undefined;
    const descriptionId = description ? `${id}-description` : undefined;
    const recipe = cotton.field;
    const labelControl = (
        <label htmlFor={htmlFor} className={recipe.label}>
            <span className={recipe.labelText}>{label}</span>
        </label>
    );
    const descriptionControl = descriptionId && (
        <div id={descriptionId} className={recipe.description}>
            {description}
        </div>
    );
    const errorControl = errorId && (
        <FieldErrors id={errorId} errors={errors} />
    );

    return (
        <FieldContext value={{ id: htmlFor, errorId, descriptionId }}>
            <div className={recipe.root}>
                {variant === "toggle" ? (
                    <div className={recipe.toggleRow}>
                        <div className={recipe.toggleText}>{labelControl}</div>
                        <div className={recipe.toggleControl}>{children}</div>
                    </div>
                ) : (
                    <>
                        {labelControl}
                        {descriptionPlacement === "before" &&
                            descriptionControl}
                        {children}
                    </>
                )}
                {(variant === "toggle" || descriptionPlacement === "after") &&
                    descriptionControl}
                {errorControl}
            </div>
        </FieldContext>
    );
}

const fileControl =
    "block min-w-0 w-full cursor-pointer truncate rounded-control text-sm text-ink-600 focus-ring disabled:cursor-not-allowed disabled:opacity-50 dark:text-ink-300 file:mr-3 file:cursor-inherit file:rounded-control file:border file:border-ink-300 file:bg-ink-100 file:px-3 file:py-2 file:font-semibold file:text-ink-900 enabled:hover:file:bg-ink-200 dark:file:border-ink-600 dark:file:bg-ink-800 dark:file:text-ink-100 dark:enabled:hover:file:bg-ink-700";

export function Input({
    id,
    rightAddon,
    controlSize = "default",
    className = "",
    "aria-describedby": describedBy,
    "aria-invalid": invalid,
    ...props
}: ComponentProps<"input"> & {
    rightAddon?: ReactNode;
    controlSize?: "default" | "lg";
}) {
    const field = useFieldControl(id, describedBy);
    const recipe = controlSize === "lg" ? cotton.inputLarge : cotton.input;
    const control =
        props.type === "file"
            ? fileControl
            : rightAddon
              ? recipe.addonControl
              : recipe.control;
    return (
        <div className={rightAddon ? recipe.addonRoot : recipe.root}>
            <input
                {...props}
                id={field.id}
                className={`${control} ${className}`}
                aria-invalid={invalid ?? (field.errorId ? true : undefined)}
                aria-describedby={field.describedBy}
            />
            {rightAddon && <div className={recipe.addon}>{rightAddon}</div>}
        </div>
    );
}

/** A controlled native date field with an explicit empty state and clear action. */
export function DateInput({
    value,
    onValueChange,
    clearLabel = "Clear date",
    disabled = false,
    readOnly = false,
    className = "",
    ...props
}: Omit<
    ComponentProps<typeof Input>,
    "type" | "value" | "defaultValue" | "onChange" | "rightAddon" | "ref"
> & {
    value: string;
    onValueChange: (value: string) => void;
    clearLabel?: string;
}) {
    const [clears, setClears] = useState(0);
    const empty = !value;
    return (
        <div className="flex items-center gap-1">
            <div className="group/date relative min-w-0 flex-1">
                <Input
                    key={clears}
                    {...props}
                    type="date"
                    value={value}
                    disabled={disabled}
                    readOnly={readOnly}
                    className={`${empty ? "text-transparent! focus:text-ink-900! dark:focus:text-ink-100!" : ""} ${className}`}
                    onChange={(event) => onValueChange(event.target.value)}
                />
                {empty && (
                    <span
                        aria-hidden="true"
                        className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm text-muted group-focus-within/date:hidden"
                    >
                        No date
                    </span>
                )}
            </div>
            <Button
                variant="ghost"
                size="xs"
                aria-label={clearLabel}
                disabled={disabled || readOnly}
                onClick={() => {
                    onValueChange("");
                    // Remount the native field to discard partially edited date segments.
                    setClears((count) => count + 1);
                }}
            >
                Clear
            </Button>
        </div>
    );
}

export function Textarea({
    id,
    className = "",
    "aria-describedby": describedBy,
    ...props
}: ComponentProps<"textarea">) {
    const field = useFieldControl(id, describedBy);
    return (
        <textarea
            {...props}
            id={field.id}
            className={`${cotton.textarea} ${className}`}
            aria-invalid={field.errorId ? true : undefined}
            aria-describedby={field.describedBy}
        />
    );
}

export function NativeSelect({
    id,
    className = "",
    style,
    "aria-describedby": describedBy,
    "aria-invalid": invalid,
    controlSize = "default",
    multiple = false,
    ...props
}: ComponentProps<"select"> & { controlSize?: "default" | "sm" | "lg" }) {
    const field = useFieldControl(id, describedBy);
    const variants = multiple
        ? {
              default: cotton.nativeSelectMultiple,
              sm: cotton.nativeSelectMultipleSmall,
              lg: cotton.nativeSelectMultipleLarge,
          }
        : {
              default: cotton.nativeSelect,
              sm: cotton.nativeSelectSmall,
              lg: cotton.nativeSelectLarge,
          };
    const recipe = variants[controlSize];
    return (
        <select
            {...props}
            multiple={multiple}
            id={field.id}
            className={`${recipe.className} ${className}`}
            style={{ ...recipe.style, ...style }}
            aria-invalid={invalid ?? (field.errorId ? true : undefined)}
            aria-describedby={field.describedBy}
        />
    );
}

export function Switch({
    id,
    name,
    checked,
    onCheckedChange,
    label,
    value = "on",
    disabled = false,
    accent = true,
    size = "md",
    className = "",
    embedded = false,
}: {
    id?: string;
    name: string;
    checked: boolean;
    onCheckedChange: (checked: boolean) => void;
    label: string;
    value?: string;
    disabled?: boolean;
    accent?: boolean;
    size?: keyof typeof cotton.switch.sizes;
    className?: string;
    /** Submit a native checkbox and dispatch the Cotton switch events. */
    embedded?: boolean;
}) {
    const field = useFieldControl(embedded ? undefined : id);
    const inputRef = useRef<HTMLInputElement>(null);
    const recipe = cotton.switch;
    const sizeRecipe = recipe.sizes[size] ?? recipe.sizes.md;
    const [ready, setReady] = useState(false);
    const [named, setNamed] = useState(label);
    const [labelledBy, setLabelledBy] = useState<string | undefined>();
    useEffect(() => {
        const frame = requestAnimationFrame(() => setReady(true));
        return () => cancelAnimationFrame(frame);
    }, []);
    useLayoutEffect(() => {
        if (!embedded) return;
        const associated = inputRef.current?.labels?.[0];
        const text = accessibleLabelText(associated);
        if (text) setNamed(text);
        setLabelledBy(associated?.id || undefined);
    }, [embedded]);

    function accessibleLabelText(element: HTMLElement | null | undefined) {
        if (!element) return "";
        // Exclude the island's JSON props script from the accessible label.
        const copy = element.cloneNode(true) as HTMLElement;
        copy.querySelectorAll("script, style").forEach((node) => node.remove());
        return (copy.textContent ?? "").replace(/\s+/g, " ").trim();
    }

    function press() {
        if (disabled) return;
        const next = !checked;
        const input = inputRef.current;
        if (embedded && input) {
            // Preserve Cotton event order: checkedChange precedes the value
            // update, then change reports it. Native label activation uses
            // the input's change handler.
            input.dispatchEvent(
                new CustomEvent("checkedChange", { bubbles: true }),
            );
            input.checked = next;
            input.dispatchEvent(new Event("change", { bubbles: true }));
        }
        onCheckedChange(next);
    }

    const trackState = !checked
        ? recipe.trackUnchecked
        : accent
          ? recipe.trackChecked
          : recipe.trackCheckedMuted;
    return (
        <div className={recipe.root}>
            {/* The label and form submit through this checkbox. Only the track takes focus. */}
            <input
                ref={inputRef}
                id={embedded ? id : undefined}
                type="checkbox"
                name={name}
                value={value}
                checked={checked}
                disabled={disabled}
                readOnly={embedded ? undefined : true}
                hidden
                className={recipe.control}
                onChange={(event) => {
                    if (!embedded || disabled) return;
                    onCheckedChange(event.currentTarget.checked);
                }}
            />
            <button
                id={embedded ? undefined : field.id}
                type="button"
                role="switch"
                aria-checked={checked}
                aria-label={named || undefined}
                aria-labelledby={embedded ? labelledBy : undefined}
                aria-describedby={embedded ? undefined : field.describedBy}
                disabled={disabled}
                onClick={press}
                className={[
                    recipe.track,
                    sizeRecipe.track,
                    ready ? recipe.trackTransition : "",
                    trackState,
                    className,
                ]
                    .filter(Boolean)
                    .join(" ")}
            >
                <span
                    className={[
                        recipe.thumb,
                        sizeRecipe.thumb,
                        ready ? recipe.thumbTransition : "",
                        checked ? sizeRecipe.on : sizeRecipe.off,
                    ]
                        .filter(Boolean)
                        .join(" ")}
                />
            </button>
        </div>
    );
}

/** A switch with a clickable label, equivalent to c-n26.toggle. */
export function Toggle({
    label,
    checked,
    onCheckedChange,
    name = "",
}: {
    label: string;
    checked: boolean;
    onCheckedChange: (checked: boolean) => void;
    name?: string;
}) {
    return (
        <label className={cotton.toggle}>
            <Switch
                embedded
                name={name}
                label=""
                size="sm"
                checked={checked}
                onCheckedChange={onCheckedChange}
            />
            <span>{label}</span>
        </label>
    );
}

export function CheckboxCard({
    checked,
    onCheckedChange,
    label,
    description,
    wrap = false,
    meta,
    children,
    disabled = false,
    className = "",
    checkboxLabel,
    checkboxDescribedBy,
    notice,
    errors,
    name,
    value,
}: {
    checked: boolean;
    onCheckedChange: (checked: boolean) => void;
    label: string;
    description?: string;
    wrap?: boolean;
    meta?: ReactNode;
    children?: ReactNode;
    disabled?: boolean;
    className?: string;
    checkboxLabel?: string;
    checkboxDescribedBy?: string;
    notice?: ReactNode;
    errors?: ReactNode;
    /** Submit the checkbox as part of its containing form. */
    name?: string;
    value?: string;
}) {
    const id = useId();
    const recipe = cotton.checkboxCard;
    function textClasses(classes: string) {
        return wrap ? classes.replace(/\btruncate\b/, "").trim() : classes;
    }
    const nestedInactive = !checked || disabled;
    return (
        <div
            className={`${recipe.root} ${recipe.selection[checked ? "checked" : "unchecked"]} ${className}`}
        >
            <label htmlFor={id} className={recipe.header}>
                <input
                    id={id}
                    type="checkbox"
                    name={name}
                    value={value}
                    checked={checked}
                    disabled={disabled}
                    onChange={(event) => onCheckedChange(event.target.checked)}
                    className={recipe.checkbox}
                    aria-label={checkboxLabel}
                    aria-labelledby={checkboxLabel ? undefined : `${id}-label`}
                    aria-describedby={
                        [
                            description ? `${id}-description` : undefined,
                            checkboxDescribedBy,
                        ]
                            .filter(Boolean)
                            .join(" ") || undefined
                    }
                />
                <span className={recipe.text}>
                    <span
                        id={`${id}-label`}
                        className={textClasses(recipe.label)}
                    >
                        {label}
                    </span>
                    {description && (
                        <span
                            id={`${id}-description`}
                            className={textClasses(recipe.description)}
                        >
                            {description}
                        </span>
                    )}
                </span>
                {meta}
            </label>
            {notice}
            {children != null &&
                typeof children !== "boolean" &&
                children !== "" && (
                    // Inert preserves field values and form submission; callers
                    // disable inputs separately when they should not be submitted.
                    <div
                        inert={nestedInactive}
                        className={`${recipe.body} ${recipe.nested[nestedInactive ? "unchecked" : "checked"]}`}
                    >
                        {children}
                    </div>
                )}
            {errors}
        </div>
    );
}

export function ChoiceInput({
    className = "",
    ...props
}: ComponentProps<"input"> & { type: "checkbox" | "radio" }) {
    return (
        <input
            {...props}
            className={`${cotton.checkboxCard.itemInput} ${className}`.trim()}
        />
    );
}

export function Checkbox(props: Omit<ComponentProps<"input">, "type">) {
    return <ChoiceInput {...props} type="checkbox" />;
}

/** A nested checkbox option inside a CheckboxCard body. */
export function CheckboxCardItem({
    name,
    value,
    label,
    defaultChecked = false,
    checked,
    disabled = false,
    onCheckedChange,
    describedBy,
    meta,
}: {
    name: string;
    value: string;
    label: string;
    defaultChecked?: boolean;
    checked?: boolean;
    disabled?: boolean;
    onCheckedChange?: (checked: boolean) => void;
    describedBy?: string;
    meta?: string;
}) {
    const recipe = cotton.checkboxCard;
    return (
        <label className={recipe.item}>
            <Checkbox
                name={name}
                value={value}
                defaultChecked={
                    checked === undefined ? defaultChecked : undefined
                }
                checked={checked}
                disabled={disabled}
                onChange={
                    onCheckedChange
                        ? (event) => onCheckedChange(event.target.checked)
                        : undefined
                }
                aria-describedby={describedBy}
            />
            <span className={recipe.itemLabel}>{label}</span>
            {meta && <span className={recipe.itemMeta}>{meta}</span>}
        </label>
    );
}

/** Text beside a CheckboxCard's label. */
export function CheckboxCardMeta({ children }: { children: ReactNode }) {
    return <span className={cotton.checkboxCard.meta}>{children}</span>;
}

export function Callout({
    children,
    className = "",
    id,
}: {
    children: ReactNode;
    className?: string;
    id?: string;
}) {
    return (
        <div
            id={id}
            role="note"
            className={`${cotton.callout.root} ${className}`}
        >
            <div className={cotton.callout.content}>
                <div className={cotton.callout.body}>{children}</div>
            </div>
        </div>
    );
}

export function RadioGroup({
    legend,
    children,
}: {
    legend: string;
    children: ReactNode;
}) {
    return (
        <fieldset className="min-w-0">
            <legend className={cotton.field.label}>{legend}</legend>
            <div className="space-y-3">{children}</div>
        </fieldset>
    );
}

export function RadioOption({
    name,
    value,
    label,
    description = "",
    checked,
    disabled = false,
    grouped = false,
    onChange,
}: {
    name: string;
    value: string;
    label: ReactNode;
    description?: string;
    checked: boolean;
    disabled?: boolean;
    grouped?: boolean;
    onChange: () => void;
}) {
    const id = useId();
    const recipe = grouped ? cotton.groupedRadioOption : cotton.radioOption;
    return (
        <label className={recipe.root}>
            <input
                type="radio"
                name={name}
                value={value}
                checked={checked}
                disabled={disabled}
                onChange={onChange}
                className={recipe.control}
                aria-labelledby={`${id}-label`}
                aria-describedby={description ? `${id}-description` : undefined}
            />
            <span className={recipe.content}>
                <span id={`${id}-label`} className={recipe.label}>
                    {label}
                </span>
                {description && (
                    <span
                        id={`${id}-description`}
                        className={recipe.description}
                    >
                        {description}
                    </span>
                )}
            </span>
        </label>
    );
}

export function RadioCards({
    legend,
    description = "",
    min = "14rem",
    errors = [],
    children,
}: {
    legend: string;
    description?: string;
    min?: string;
    errors?: string[];
    children: ReactNode;
}) {
    const id = useId();
    const errorId = errors.length ? `${id}-errors` : undefined;
    const descriptionId = description ? `${id}-description` : undefined;
    const recipe = cotton.radioCards.group;
    const style = {
        "--radio-card-min": min,
        gridTemplateColumns: recipe.gridTemplateColumns,
    } as CSSProperties;
    return (
        <fieldset
            className={recipe.root}
            aria-invalid={errorId ? true : undefined}
            aria-describedby={
                [descriptionId, errorId].filter(Boolean).join(" ") || undefined
            }
        >
            {legend && <legend className={recipe.legend}>{legend}</legend>}
            {descriptionId && (
                <p id={descriptionId} className={recipe.description}>
                    {description}
                </p>
            )}
            <div className={recipe.grid} style={style}>
                {children}
            </div>
            {errorId && <FieldErrors id={errorId} errors={errors} />}
        </fieldset>
    );
}

export function RadioCard({
    name,
    value,
    label,
    description = "",
    details,
    wrap = true,
    example = "",
    reason = "",
    disabled = false,
    checked,
    onChange,
    autoFocus,
    flair,
    className = "",
    children,
}: {
    name: string;
    value: string;
    label: string;
    description?: string;
    details?: ReactNode;
    wrap?: boolean;
    example?: string;
    reason?: string;
    disabled?: boolean;
    checked: boolean;
    onChange: () => void;
    autoFocus?: boolean;
    flair?: ReactNode;
    className?: string;
    children?: ReactNode;
}) {
    const recipe = cotton.radioCards.card;
    const control = (
        <>
            <input
                type="radio"
                name={name}
                value={value}
                disabled={disabled}
                checked={checked}
                onChange={onChange}
                autoFocus={autoFocus}
                className={recipe.input}
            />
            <span className={recipe.content}>
                <span className={wrap ? recipe.label : recipe.labelUnwrapped}>
                    <span
                        className={
                            wrap ? recipe.flairText : recipe.flairTextUnwrapped
                        }
                    >
                        {label}
                        {flair && (
                            <span
                                className={
                                    wrap ? recipe.flair : recipe.flairUnwrapped
                                }
                            >
                                {flair}
                            </span>
                        )}
                    </span>
                </span>
                {disabled && reason ? (
                    <span className={recipe.reason}>{reason}</span>
                ) : (
                    description && (
                        <span
                            className={
                                wrap
                                    ? recipe.description
                                    : recipe.descriptionUnwrapped
                            }
                        >
                            {description}
                        </span>
                    )
                )}
                {details != null &&
                    typeof details !== "boolean" &&
                    details !== "" && (
                        <span className={recipe.details}>{details}</span>
                    )}
                {example && !disabled && (
                    <span
                        className={recipe.example}
                        tabIndex={0}
                        title={example}
                    >
                        <Icon name="info" className={recipe.exampleIcon} />
                        <span className={recipe.exampleText}>{example}</span>
                    </span>
                )}
            </span>
        </>
    );
    const rootClass = `${disabled ? recipe.disabled : recipe.enabled} ${className}`;
    // A field inside a choice needs its own label, outside the radio's label.
    if (children) {
        return (
            <div className={`${rootClass} flex-col`}>
                <label className="flex w-full cursor-[inherit] items-start gap-3">
                    {control}
                </label>
                <div className="w-full">{children}</div>
            </div>
        );
    }
    return <label className={rootClass}>{control}</label>;
}

/** A striped heading above a plain body, with clipped right corners. */
export function BevelledCard({
    header,
    children,
    className = "",
}: {
    header: ReactNode;
    children: ReactNode;
    className?: string;
}) {
    const [root, heading, body] = cotton.bevelledCard;
    return (
        <div className={className ? `${root} ${className}` : root}>
            <div className={heading}>{header}</div>
            <div className={body}>{children}</div>
        </div>
    );
}

export function Card({
    children,
    header,
    flush = false,
    className = "",
}: {
    children: ReactNode;
    header?: ReactNode;
    flush?: boolean;
    className?: string;
}) {
    const extra = className ? ` ${className}` : "";
    if (header !== undefined) {
        const [root, heading, body] = flush
            ? cotton.flushCardWithHeader
            : cotton.cardWithHeader;
        return (
            <div className={`${root}${extra}`}>
                <div className={heading}>{header}</div>
                <div className={body}>{children}</div>
            </div>
        );
    }
    return <div className={`${cotton.card}${extra}`}>{children}</div>;
}

export function Table({
    children,
    hover = true,
    density = "standard",
    className = "",
}: {
    children: ReactNode;
    hover?: boolean;
    density?: "standard" | "compact";
    className?: string;
}) {
    const recipe =
        density === "compact"
            ? cotton.tableCompact
            : hover
              ? cotton.table
              : cotton.tableStatic;
    return (
        <div className={recipe[0]}>
            <table className={`${recipe[1]} ${className}`}>{children}</table>
        </div>
    );
}

export function Divider({ className = "" }: { className?: string }) {
    const [root, left, right] = cotton.divider;
    return (
        <div role="separator" className={`${root} ${className}`.trim()}>
            <span className={left} />
            <span className={right} />
        </div>
    );
}

/** Use an always-visible underline for links within a sentence. */
export function Link({
    children,
    trailing,
    busy = false,
    className = "",
    tone = "accent",
    underline = "hover",
    ...props
}: ComponentProps<"a"> & {
    busy?: boolean;
    trailing?: ReactNode;
    underline?: "hover" | "always" | "dashed" | "none";
    /** Tones use the corresponding `<c-n26.link>` recipe. */
    tone?: "accent" | "current" | "muted" | "danger";
}) {
    const busyProps = useBusyControl(busy);
    const recipe = {
        accent: cotton.link,
        current: cotton.linkCurrent,
        muted: cotton.linkMuted,
        danger: cotton.linkDanger,
    }[tone];
    return (
        <a {...props} {...busyProps} className={`${recipe[0]} ${className}`}>
            <span className={cotton.linkUnderline[underline]}>{children}</span>
            {trailing}
        </a>
    );
}

export function Badge({
    children,
    className = "",
    color = "amber",
}: {
    children: ReactNode;
    className?: string;
    color?: keyof typeof cotton.badge;
}) {
    const recipe = cotton.badge[color];
    return <span className={`${recipe} ${className}`}>{children}</span>;
}

const badgeLink = cotton.badgeLink as {
    soft: Record<string, string>;
    solid: Record<string, string>;
};

/** A small linked badge. Solid uses the filled colour. */
export function BadgeLink({
    href,
    color,
    solid = false,
    current = false,
    children,
}: {
    href: string;
    color: string;
    solid?: boolean;
    current?: boolean;
    children: ReactNode;
}) {
    const group = solid ? badgeLink.solid : badgeLink.soft;
    return (
        <a
            href={href}
            className={group[color] ?? group.ink}
            aria-current={current ? "page" : undefined}
        >
            {children}
        </a>
    );
}

export const changelogRecipe = cotton.changelog;
export const navlistSidebarRecipe = cotton.navlistSidebar;

export function StagedBadge() {
    return <Badge className="ml-1">Staged</Badge>;
}

export function ActionBar({
    children,
    trailing,
    className = "",
    surface = true,
    spaced = true,
    ...props
}: ComponentProps<"div"> & {
    trailing?: ReactNode;
    /** The tinted band behind the controls; false for a bare row. */
    surface?: boolean;
    /** False when the parent already spaces its children. */
    spaced?: boolean;
}) {
    const bar = surface ? cotton.actionBar[0] : cotton.actionBarPlain;
    return (
        <div
            {...props}
            className={`${bar} ${spaced ? "mb-3" : ""} ${className}`}
        >
            {children}
            {trailing && <div className={cotton.actionBar[1]}>{trailing}</div>}
        </div>
    );
}

export function IndicatorDot() {
    return (
        <svg
            aria-hidden="true"
            className="size-4"
            viewBox="0 0 24 24"
            fill="currentColor"
        >
            <circle cx="12" cy="12" r="4" />
        </svg>
    );
}

export function Icon({
    name,
    className = "size-4",
    tone = "current",
    strokeWidth,
    label,
}: {
    name: keyof typeof cotton.icons;
    className?: string;
    tone?: "current" | "accent" | "muted";
    strokeWidth?: number;
    label?: string;
}) {
    const color = { current: "", accent: "text-accent", muted: "text-muted" }[
        tone
    ];
    return (
        <svg
            className={color ? `${className} ${color}` : className}
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={strokeWidth ?? (name === "search" ? 1.5 : 2)}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden={label ? undefined : true}
            role={label ? "img" : undefined}
            aria-label={label}
        >
            {cotton.icons[name].map(({ tag, attrs }, key) =>
                createElement(tag, { ...attrs, key }),
            )}
        </svg>
    );
}

/** An SVG element from `n26/badges.py`: allowlisted tags and attributes. */
export type SvgNode = {
    tag: string;
    props: Record<string, string>;
    children?: (SvgNode | string)[];
};

/** A badge beside a name: its accessible name and its artwork. */
export type BadgeMark = { label: string; svg: SvgNode };

// Validate tags and attributes against the exported platform SVG allowlist
// before creating elements.
const SVG_TAGS = new Set(cotton.svgTags);
const SVG_PROPS = new Set(cotton.svgProps);

function svgProps(props: Record<string, string>) {
    return Object.fromEntries(
        Object.entries(props).filter(
            ([name, value]) =>
                SVG_PROPS.has(name) &&
                (name !== "href" || value.trim().startsWith("#")) &&
                (!value.toLowerCase().includes("url(") ||
                    value.trim().toLowerCase().startsWith("url(#")),
        ),
    );
}

export function SvgArt({ node }: { node: SvgNode }): ReactNode {
    if (!SVG_TAGS.has(node.tag)) return null;
    const props: Record<string, string> = svgProps(node.props);
    // The wrapper supplies the badge's accessible name; hide its SVG from
    // assistive technology.
    if (node.tag === "svg") {
        props["aria-hidden"] = "true";
        props.focusable = "false";
    }
    return createElement(
        node.tag,
        props,
        ...(node.children ?? []).map((child, key) =>
            typeof child === "string" ? (
                child
            ) : (
                <SvgArt key={key} node={child} />
            ),
        ),
    );
}

export function Artwork({
    node,
    className = cotton.userLink.flair,
    tone = "current",
}: {
    node: SvgNode;
    className?: string;
    tone?: "current" | "ink";
}) {
    return (
        <span
            className={`${className} ${tone === "ink" ? "text-ink-800 dark:text-ink-200" : ""}`.trim()}
            aria-hidden="true"
        >
            <SvgArt node={node} />
        </span>
    );
}

export function ColorSwatch({ color }: { color: string }) {
    return color ? (
        <span
            className={cotton.colorSwatch}
            style={{ background: color }}
            aria-hidden="true"
        />
    ) : null;
}

/** Trailing colour mark. The word joiner keeps the disc on the last word.
 * Hide the joiner from assistive tech so the accessible name stays the words.
 * Keep the wrapper inline so the swatch can use its own vertical-align. */
export function ColorTag({ color }: { color: string }) {
    return color ? (
        <>
            <span aria-hidden="true">{"\u2060"}</span>
            <span className="ml-[0.4em] [&>span]:mr-0">
                <ColorSwatch color={color} />
            </span>
        </>
    ) : null;
}

/** A name with its colour mark after it. */
export function ColorName({ name, color }: { name: string; color: string }) {
    return (
        <>
            {name}
            <ColorTag color={color} />
        </>
    );
}

/** A name with optional trailing artwork. Current inherits the surrounding
 * text colour. Ink uses the body colour, including in dark mode. */
export function FlairName({
    name,
    artwork,
    tone = "current",
}: {
    name: string;
    artwork: SvgNode | null;
    tone?: "current" | "ink";
}) {
    return (
        <span
            className={`${cotton.userLink.plain}${tone === "ink" ? " text-ink-800 dark:text-ink-200" : ""}`}
        >
            {name}
            {artwork && <Artwork node={artwork} tone={tone} />}
        </span>
    );
}

/**
 * Render a name and optional badge using the current text colour. Omit href to
 * use plain text inside other controls.
 */
export function UserLink({
    name,
    href,
    badge,
    tone = "current",
    wrap = false,
}: {
    name: string;
    href?: string;
    badge?: BadgeMark | null;
    /** Allow long names to wrap within an activity row or breadcrumb. */
    wrap?: boolean;
    /** Accent matches a standalone profile link. Current inherits the line. */
    tone?: "current" | "accent";
}) {
    const recipe = cotton.userLink;
    const width = wrap ? ` ${recipe.wrap}` : "";
    const mark = badge && (
        <span
            className={recipe.flair}
            role="img"
            aria-label={badge.label}
            title={badge.label}
        >
            <SvgArt node={badge.svg} />
        </span>
    );
    const linkClass =
        tone === "accent"
            ? `${cotton.link[0]} inline-flex items-center whitespace-nowrap`
            : recipe.link;
    if (!href)
        return (
            <span className={recipe.plain + width}>
                {name}
                {mark}
            </span>
        );
    return (
        <a href={href} className={linkClass + width}>
            <span className={recipe.text}>{name}</span>
            {mark}
        </a>
    );
}

/** Classes for the site navigation account button. */
export const siteNavAccountButton = cotton.siteNavTrigger.button;

/** Account button content: name, icons and unread count. */
export function SiteNavAccount({
    name,
    unread,
}: {
    name: ReactNode;
    unread: number;
}) {
    const recipe = cotton.siteNavTrigger;
    return (
        <>
            <span className={recipe.name}>{name}</span>
            <span className={recipe.icons}>
                <Icon
                    name="ellipsis-vertical"
                    className="size-4"
                    strokeWidth={1.7}
                />
                <Icon
                    name="chevron-down"
                    className="size-3"
                    strokeWidth={2.5}
                />
            </span>
            <Icon
                name="user-round"
                className={recipe.mobileIcon}
                strokeWidth={1.7}
            />
            <CountBadge count={unread} className={recipe.badge} />
        </>
    );
}

/**
 * Hide zero counts and cap displayed counts at max. With label, announce the
 * uncapped count followed by label as a suffix.
 */
export function CountBadge({
    count,
    max = 99,
    label,
    className = "",
}: {
    count: number;
    max?: number;
    label?: string;
    className?: string;
}) {
    if (!count) return null;
    return (
        <span className={`${cotton.countBadge.root} ${className}`}>
            <span aria-hidden="true">{count > max ? `${max}+` : count}</span>
            {label && (
                <span className={cotton.countBadge.spoken}>
                    {count} {label}
                </span>
            )}
        </span>
    );
}

/** The design gallery's mark for a React interaction or component. */
export function ReactMark({ label }: { label?: string } = {}) {
    const mark = cotton.reactMark;
    return (
        <svg
            viewBox={mark.viewBox}
            className={mark.className}
            role="img"
            aria-label={label ?? mark.label}
        >
            <circle {...mark.dot} />
            <g {...mark.group}>
                {mark.orbits.map((orbit, key) => (
                    <ellipse key={key} {...orbit} />
                ))}
            </g>
        </svg>
    );
}

export function SearchBar({
    value,
    onChange,
    label,
    name,
}: {
    value: string;
    onChange?: (value: string) => void;
    label: string;
    /** When set, the field posts with the surrounding form and Enter submits it. */
    name?: string;
}) {
    const generatedId = useId();
    const id = name ? `search-${name}` : generatedId;
    const input = useRef<HTMLInputElement>(null);
    const posted = name !== undefined;
    return (
        <div role="search" className={cotton.search.root}>
            <div className={cotton.search.group}>
                <span className={cotton.search.icon} aria-hidden="true">
                    <Icon name="search" strokeWidth={2} />
                </span>
                <label htmlFor={id} className={cotton.search.label}>
                    {label}
                </label>
                <input
                    ref={input}
                    id={id}
                    type="search"
                    name={name}
                    placeholder={label}
                    autoComplete="off"
                    className={cotton.search.input}
                    {...(posted
                        ? { defaultValue: value }
                        : {
                              value,
                              onChange: (event: {
                                  target: { value: string };
                              }) => onChange?.(event.target.value),
                          })}
                    onKeyDown={
                        posted
                            ? undefined
                            : (event) => {
                                  if (event.key === "Enter")
                                      event.preventDefault();
                              }
                    }
                />
                {!posted && value && (
                    <button
                        type="button"
                        className={cotton.search.clear}
                        aria-label="Clear search"
                        onClick={() => {
                            onChange?.("");
                            input.current?.focus();
                        }}
                    >
                        <Icon name="x" />
                    </button>
                )}
            </div>
        </div>
    );
}

export type PickOption = {
    key: string;
    name: string;
    detail: string;
    grantedBy: string;
    fixedBecause: string;
    picked: boolean;
};

/**
 * A checkbox option. Granted and priced assignments are disabled so the form
 * cannot remove them.
 */
export function PickBox({
    option,
    name,
    checked,
    onChange,
}: {
    option: PickOption;
    name: string;
    checked: boolean;
    onChange: (checked: boolean) => void;
}) {
    const recipe = cotton.pickList;
    const fixed = !!(option.grantedBy || option.fixedBecause);
    const remark = option.grantedBy
        ? `From ${option.grantedBy}`
        : option.fixedBecause || option.detail;
    return (
        <label
            className={fixed ? recipe.boxFixed : recipe.box}
            title={
                option.grantedBy
                    ? `From ${option.grantedBy}`
                    : option.fixedBecause || undefined
            }
        >
            <input
                type="checkbox"
                name={name}
                value={option.key}
                checked={checked}
                disabled={fixed}
                onChange={(event) => onChange(event.target.checked)}
                className={recipe.checkbox}
            />
            <span className={recipe.text}>
                <span className={recipe.name}>{option.name}</span>
                {remark && <span className={recipe.remark}>{remark}</span>}
            </span>
        </label>
    );
}

export function PickLegend({
    name,
    caption,
    tone = "default",
    className,
}: {
    name: string;
    caption: string;
    tone?: "default" | "muted";
    className?: string;
}) {
    const recipe =
        tone === "muted" ? cotton.pickList.mutedLegend : cotton.pickList.legend;

    return (
        <legend className={className ? `${recipe} ${className}` : recipe}>
            {name}
            {caption && (
                <>
                    {" "}
                    <span className={cotton.pickList.caption}>{caption}</span>
                </>
            )}
        </legend>
    );
}

/** Named groups of checkbox options using the c-n26.tick-list layout. */
export function TickList({ children }: { children: ReactNode }) {
    return <div className={cotton.tickList.root}>{children}</div>;
}

export function TickListGroup({
    name,
    children,
}: {
    name: string;
    children: ReactNode;
}) {
    return (
        <fieldset>
            <legend className={cotton.tickList.legend}>{name}</legend>
            <div className={cotton.tickList.options}>{children}</div>
        </fieldset>
    );
}

export function TickListOption({
    name,
    value,
    label,
    checked,
    disabled = false,
    onChange,
}: {
    name: string;
    value: string;
    label: string;
    checked: boolean;
    disabled?: boolean;
    onChange: (checked: boolean) => void;
}) {
    const recipe = cotton.tickList;
    return (
        <label className={disabled ? recipe.labelDisabled : recipe.label}>
            <input
                type="checkbox"
                name={name}
                value={value}
                checked={checked}
                disabled={disabled}
                className={recipe.input}
                onChange={(event) => onChange(event.target.checked)}
            />
            <span className={recipe.text}>
                <span className={recipe.name}>{label}</span>
            </span>
        </label>
    );
}

export {
    ActionMenu,
    ActionMenuIcon,
    type ActionMenuItem,
    type ActionMenuProps,
} from "./ActionMenu";
export {
    FilterChoice,
    FilterForm,
    type FilterChoiceField,
    type FilterFormProps,
} from "./FilterForm";
export {
    FilterMenu,
    type FilterMenuSize,
    type FilterOption,
} from "./FilterMenu";
export { RangeMenu } from "./RangeMenu";
export {
    MenuButton,
    MenuAction,
    MenuGroup,
    MenuLink,
    MenuSeparator,
    MenuSubmit,
} from "./Menu";
export { ThemeChoice, type ThemeChoiceProps } from "./ThemeChoice";
export {
    QuickSwitcher,
    type QuickSwitcherProps,
    type SwitcherRow,
} from "./QuickSwitcher";
export { HelpPopover } from "./HelpPopover";
export { Tooltip } from "./Tooltip";
export { GangFigures, type GangFiguresData } from "./GangFigures";
export { GangListFigures, type GangListFiguresData } from "./GangListFigures";
export { Pagination, type PaginationData } from "./Pagination";
export { RosterBreakdown, type RosterSummaryData } from "./RosterBreakdown";
export { IncomeTooltip, type IncomeTooltipProps } from "./IncomeTooltip";
export { NameList, type CountedName } from "./NameList";
export {
    ModelPreview,
    isModelPreview,
    ModelCardBody,
    type ModelPreviewProps,
} from "./ModelPreview";
export {
    CardChoice,
    CardControlsContext,
    ChoiceVisibilityButton,
    type CardChoiceControl,
} from "./CardChoice";
export {
    useAnchoredPlacement,
    useDismiss,
    type AnchoredPlacementOptions,
} from "./anchoredPanel";

export {
    SortableTable,
    compareTableValues,
    type TableView,
    type TableColumn,
    type TableGroup,
} from "./SortableTable";

export {
    campaignViewHref,
    applyCampaignChanges,
    useCampaignChanges,
    openCampaignRoll,
    registerCampaignDialogLifecycle,
    openCampaignDialog,
    runCampaignDialog,
    guardDialogSubmission,
    useCampaignDialogRequests,
} from "./campaignNavigation";

type WorkflowContentsProps = {
    fullWidth?: boolean;
    title: ReactNode;
    mark?: ReactNode;
    lead?: ReactNode;
    breadcrumb: ReactNode;
    breadcrumbActions?: ReactNode;
    actions?: ReactNode;
    trailing?: ReactNode;
    progress?: ReactNode;
    children: ReactNode;
    footer: ReactNode;
    headingRef?: Ref<HTMLHeadingElement>;
};
function WorkflowContents({
    fullWidth,
    title,
    mark,
    lead,
    breadcrumb,
    breadcrumbActions,
    actions,
    trailing,
    progress,
    children,
    footer,
    headingRef,
}: WorkflowContentsProps) {
    const recipe = cotton.workflowPage;
    const body = (
        <>
            {children}
            {footer && <div className={recipe.footer}>{footer}</div>}
        </>
    );
    return (
        <>
            <PageHeader
                title={title}
                mark={mark}
                lead={lead}
                breadcrumb={breadcrumb}
                breadcrumbActions={breadcrumbActions}
                actions={actions}
                trailing={trailing}
                headingRef={headingRef}
            />
            {progress ? (
                <div
                    className={
                        fullWidth
                            ? recipe.flowLayout.wideRoot
                            : recipe.flowLayout.root
                    }
                >
                    <div className={recipe.flowLayout.columns}>
                        {progress}
                        <div className={recipe.flowLayout.body}>{body}</div>
                    </div>
                </div>
            ) : (
                body
            )}
        </>
    );
}
export function ModelHeader({
    tabs,
    tabActions,
    children,
    ...props
}: Omit<WorkflowContentsProps, "footer"> & {
    tabs?: ModelScreenTab[];
    tabActions?: ReactNode;
}) {
    return (
        <div data-busy="off" className={cotton.modelHeader}>
            <WorkflowContents {...props} footer={null}>
                {!!tabs?.length && (
                    <div className="flex items-center gap-2">
                        <ModelScreenTabs
                            tabs={tabs}
                            className="min-w-0 flex-1"
                        />
                        {tabActions && (
                            <div className="shrink-0">{tabActions}</div>
                        )}
                    </div>
                )}
                {children}
            </WorkflowContents>
        </div>
    );
}

export function WorkflowLayout({ fullWidth, ...props }: WorkflowContentsProps) {
    return (
        <div
            data-busy="off"
            className={
                fullWidth
                    ? cotton.workflowPage.wideRoot
                    : cotton.workflowPage.root
            }
        >
            <WorkflowContents fullWidth={fullWidth} {...props} />
        </div>
    );
}

/** Use layout="edit" for a single column of settings or related actions. */
export function PageFrame({
    layout,
    className = "flex flex-col gap-6",
    ...props
}: Omit<WorkflowContentsProps, "footer"> &
    (
        | { layout: "edit"; className?: never }
        | { layout?: never; className?: string }
    )) {
    return (
        <div className={layout === "edit" ? "max-w-3xl space-y-6" : className}>
            <WorkflowContents {...props} footer={null} />
        </div>
    );
}
export function WorkflowPage({
    fullWidth,
    title,
    mark,
    lead,
    breadcrumb,
    breadcrumbActions,
    actions,
    trailing,
    progress,
    children,
    footer,
    headingRef,
    ...form
}: Omit<ComponentProps<"form">, "title"> & WorkflowContentsProps) {
    return (
        <form
            {...form}
            data-busy="off"
            className={
                progress || fullWidth
                    ? cotton.workflowPage.wideRoot
                    : cotton.workflowPage.root
            }
        >
            <WorkflowContents
                {...{
                    fullWidth,
                    title,
                    mark,
                    lead,
                    breadcrumb,
                    breadcrumbActions,
                    actions,
                    trailing,
                    progress,
                    children,
                    footer,
                    headingRef,
                }}
            />
        </form>
    );
}

export function FormSection({
    title,
    description,
    boxed = false,
    children,
}: {
    title?: ReactNode;
    description?: ReactNode;
    boxed?: boolean;
    children: ReactNode;
}) {
    const s = cotton.workflowPage.section;
    return (
        <section className={boxed ? `${s[0]} n26-form-section-card` : s[0]}>
            {(title || description) && (
                <div className={s[1]}>
                    {title && <h2 className={s[2]}>{title}</h2>}
                    {description && <p className={s[3]}>{description}</p>}
                </div>
            )}
            <div className={s[4]}>{children}</div>
        </section>
    );
}

export function Breadcrumbs({
    items,
}: {
    items: Array<{
        label: ReactNode;
        href?: string;
        onClick?: ComponentProps<"a">["onClick"];
    }>;
}) {
    const b = cotton.workflowPage.breadcrumb;
    return (
        <nav aria-label="Breadcrumb">
            <ol
                className={b.list}
                style={{ "--bc-separator": "'/'" } as CSSProperties}
            >
                {items.map((item, i) => (
                    <li key={i} className={b.item}>
                        {item.href ? (
                            <a
                                href={item.href}
                                onClick={item.onClick}
                                className={b.link}
                            >
                                {item.label}
                            </a>
                        ) : (
                            <span
                                className={
                                    i === items.length - 1
                                        ? b.current
                                        : undefined
                                }
                                aria-current={
                                    i === items.length - 1 ? "page" : undefined
                                }
                            >
                                {item.label}
                            </span>
                        )}
                    </li>
                ))}
            </ol>
        </nav>
    );
}

export { useWorkflowForm, type WorkflowResult } from "./useWorkflowForm";

export {
    HireCatalogue,
    type CatalogueData,
    type HireEntry,
    type HireSection,
    type HireGroup,
    type HireOption,
} from "./HireCatalogue";

export { Alert, type AlertTone } from "./Alert";

export {
    CatalogueFrame,
    type CatalogueEntry,
    type CatalogueSection,
    type CatalogueFilters,
} from "./CatalogueFrame";

export {
    EquipmentRow,
    equipmentDraft,
    type EquipmentDraft,
    EquipmentChoices,
    equipmentDefaults,
    Tally,
    EquipmentRail,
    type EquipmentEntry,
    type EquipmentPurchase,
    type EquipmentChoice,
} from "./Equipment";

export {
    ModelCard,
    ModelCardTools,
    isModelCard,
    type ModelCardData,
} from "./ModelCard";
export { ModelScreenTabs, type ModelScreenTab };

export {
    EquipmentModel,
    EquipmentBudget,
    isEquipmentModel,
    isModelScreen,
    type EquipmentModelData,
} from "./EquipmentModel";

export { SectionNav, type SectionNavProps } from "./SectionNav";
export { TabLinks, type TabLink } from "./TabLinks";
export { Tabs, type PanelTab } from "./Tabs";
export {
    ActionLinks,
    ButtonGroup,
    DividedList,
    DividedListItem,
    InlineGroup,
    SplitRow,
    Stack,
} from "./Layout";
export { RichText, type RichTextNode } from "./RichText";

export { choiceRecipes, type ChoiceRecipes } from "./ChoiceRecipes";
export { RollResult } from "./RollResult";

export { PaymentFigures, type PaymentFiguresData } from "./PaymentFigures";

export {
    ActionFacts,
    type ActionFactsData,
    ActionText,
    ActionDetail,
    ActionFooterLink,
    ActionAttempts,
} from "./ActionFacts";

export {
    InlineError,
    LiveRegion,
    SectionHeading,
    StatusText,
    Text,
} from "./Typography";

export {
    RecordTableControls,
    type ListingFilter,
    type RecordTableControlsProps,
} from "./RecordTableControls";

export { SelectionLinks } from "./FilterMenu";

export { BulkSelection } from "./BulkSelection";
export { SheetMember, type Member } from "./SheetMember";
export { ModelCardTabs } from "./ModelCardTabs";
