import {
    useId,
    useLayoutEffect,
    useRef,
    useState,
    type FormEvent,
    type ReactNode,
} from "react";
import {
    Button,
    Dialog,
    EquipmentChoices,
    Field,
    InlineError,
    FormActions,
    Input,
    NativeSelect,
    RadioCard,
    RadioCards,
    RatingBaseline,
    SaveOnEnter,
    StatusText,
    Text,
} from "../../ui";
import { CounterChangeField, useCounterChange } from "../../ui/CounterChange";
import { equipmentDefaults } from "../../ui/Equipment";
import { replacementPrice } from "../../ui/equipmentPrice";
import type { FormErrors } from "../../http/command";
import type {
    CounterDialogData,
    EquipmentDialogData,
    RatingDialogData,
    RenameDialogData,
} from "./types";

type DialogProps = {
    title: string;
    lead?: string;
    pending: string;
    blocked: boolean;
    errors: FormErrors;
    onDismiss: () => void;
    onSave: (event: FormEvent<HTMLFormElement>) => void;
    returnFocusId?: string;
    children: ReactNode;
    actions: ReactNode;
    defaultButton?: string;
    disableDefault?: boolean;
    recoveryAction?: ReactNode;
    signIn?: ReactNode;
    clearError?: (name: string) => void;
};

function EditDialog({
    children,
    actions,
    blocked,
    pending,
    errors,
    defaultButton,
    disableDefault = false,
    recoveryAction,
    signIn,
    clearError,
    ...dialog
}: DialogProps) {
    const form = useRef<HTMLFormElement>(null);
    const recovering = !!recoveryAction;
    useLayoutEffect(() => {
        if (pending) return;
        if (recovering || errors.__all__?.length) {
            form.current
                ?.querySelector<HTMLElement>(
                    'button[type="submit"]:not(:disabled)',
                )
                ?.focus();
        } else if (Object.keys(errors).length) {
            form.current
                ?.querySelector<HTMLElement>('[aria-invalid="true"]')
                ?.focus();
        }
    }, [pending, errors, recovering]);
    return (
        <Dialog
            title={dialog.title}
            lead={dialog.lead}
            pending={!!pending || recovering}
            formProps={
                clearError
                    ? {
                          ref: form,
                          noValidate: true,
                          onChange: (event) => {
                              if (event.target instanceof HTMLInputElement)
                                  clearError(event.target.name);
                          },
                      }
                    : undefined
            }
            onDismiss={dialog.onDismiss}
            returnFocusId={dialog.returnFocusId}
            onSubmit={dialog.onSave}
        >
            <fieldset disabled={blocked} className="min-w-0 space-y-3">
                {children}
            </fieldset>
            {errors.__all__?.map((message) => (
                <InlineError className="wrap-anywhere" key={message}>
                    {message}
                </InlineError>
            ))}
            <FormActions
                issueCount={
                    Object.entries(errors).filter(
                        ([name, issues]) =>
                            name !== "__all__" && issues?.length,
                    ).length
                }
            >
                {signIn}
                <Button
                    variant="ghost"
                    onClick={dialog.onDismiss}
                    disabled={blocked}
                >
                    Cancel
                </Button>
                {recoveryAction ?? (
                    <>
                        {defaultButton && (
                            <Button
                                type="submit"
                                variant="success"
                                busy={!!pending}
                                disabled={blocked || disableDefault}
                            >
                                {defaultButton}
                            </Button>
                        )}
                        {actions}
                    </>
                )}
            </FormActions>
        </Dialog>
    );
}

type State = Omit<
    DialogProps,
    | "title"
    | "lead"
    | "children"
    | "actions"
    | "defaultButton"
    | "disableDefault"
>;

export function RenameEditor({
    data,
    ...state
}: State & { data: RenameDialogData }) {
    const id = useId();
    return (
        <EditDialog
            title="Edit name"
            lead={data.name}
            {...state}
            defaultButton="Save"
            actions={null}
        >
            <Field
                label="Name"
                htmlFor={id}
                errors={state.errors.name ?? data.errors}
            >
                <Input
                    id={id}
                    name="name"
                    defaultValue={data.value}
                    maxLength={200}
                    autoComplete="off"
                    required
                    autoFocus
                />
            </Field>
        </EditDialog>
    );
}

export function RatingEditor({
    data,
    ...state
}: State & { data: RatingDialogData }) {
    const id = useId();
    return (
        <EditDialog
            title="Override base rating"
            {...state}
            errors={{
                ...state.errors,
                __all__: state.errors.__all__ ?? data.formErrors,
            }}
            actions={
                <>
                    <Button
                        type="submit"
                        variant="success"
                        disabled={state.blocked}
                        busy={state.pending === "rating"}
                    >
                        Save
                    </Button>
                    <Button
                        type="submit"
                        name="act"
                        value="remove-override"
                        disabled={state.blocked || !data.hasOverride}
                        busy={state.pending === "remove-override"}
                        formNoValidate
                    >
                        Remove override
                    </Button>
                </>
            }
        >
            <RatingBaseline rating={data.defaultRating} />
            <Field
                label="Base rating (¢)"
                htmlFor={id}
                errors={state.errors.rating ?? data.errors}
                description={data.description}
            >
                <Input
                    id={id}
                    type="number"
                    name="rating"
                    defaultValue={data.value}
                    min={-2147483647}
                    max={2147483647}
                    required
                    autoFocus
                />
            </Field>
        </EditDialog>
    );
}

export function CounterEditor({
    data,
    ...state
}: State & { data: CounterDialogData }) {
    const counter = useCounterChange({ ...data, errors: state.errors.change });
    return (
        <EditDialog
            title={`Edit ${data.name}`}
            {...state}
            defaultButton="Save"
            disableDefault={counter.blocked}
            actions={null}
        >
            <CounterChangeField counter={counter} autoFocus />
        </EditDialog>
    );
}

export function EquipmentEditor({
    data,
    ...state
}: State & { data: EquipmentDialogData }) {
    const id = useId();
    const [selection, setSelection] = useState(() =>
        equipmentDefaults(data.choices),
    );
    const [accessories, setAccessories] = useState("stash");
    const difference =
        data.kind === "rechoose" ? replacementPrice(data, selection) : null;
    const reassign = data.kind === "reassign" && !data.weapons?.length;
    const moveToModel = reassign && !!data.models.length;
    const variant =
        data.submit_variant === "danger" || data.submit_variant === "primary"
            ? data.submit_variant
            : "success";
    const destination =
        data.kind === "detach"
            ? "held"
            : data.weapons?.length
              ? "weapon"
              : "model";
    return (
        <EditDialog
            title={data.title}
            lead={data.lead}
            {...state}
            actions={
                <>
                    {moveToModel && data.submit_label && (
                        <SaveOnEnter name="to" value="model" />
                    )}
                    {reassign && (
                        <Button
                            type="submit"
                            name="to"
                            value="stash"
                            variant={moveToModel ? "default" : variant}
                            disabled={state.blocked}
                            busy={state.pending === "stash"}
                        >
                            To the stash
                        </Button>
                    )}
                    {data.submit_label && (!reassign || moveToModel) && (
                        <Button
                            type="submit"
                            name="to"
                            value={destination}
                            variant={variant}
                            disabled={state.blocked}
                            busy={!!state.pending && state.pending !== "stash"}
                        >
                            {data.submit_label}
                        </Button>
                    )}
                </>
            }
        >
            {data.kind === "rechoose" && (
                <>
                    <input
                        type="hidden"
                        name="selection"
                        value={JSON.stringify(selection)}
                    />
                    <EquipmentChoices
                        groups={data.choices}
                        selected={selection}
                        label={data.name}
                        onChange={setSelection}
                    />
                    <StatusText variant="body">
                        {difference === null
                            ? "Price preview unavailable."
                            : difference > 0
                              ? `Options charge ${difference}¢`
                              : difference < 0
                                ? `Options refund ${-difference}¢`
                                : "No price change"}
                    </StatusText>
                </>
            )}
            {data.kind === "sell" && data.keepable && (
                <RadioCards legend={`Accessories: ${data.keepable}`}>
                    <RadioCard
                        name="accessories"
                        value="stash"
                        label={data.keep_label ?? "Keep accessories"}
                        description={data.keep_detail}
                        checked={accessories === "stash"}
                        onChange={() => setAccessories("stash")}
                    />
                    <RadioCard
                        name="accessories"
                        value="sell"
                        label={data.sell_all_label ?? "Sell accessories"}
                        description={data.sell_all_detail}
                        checked={accessories === "sell"}
                        onChange={() => setAccessories("sell")}
                    />
                </RadioCards>
            )}
            {data.kind === "accessorise" && !!data.accessories?.length && (
                <Field label="Accessory" htmlFor={`${id}-accessory`}>
                    <NativeSelect id={`${id}-accessory`} name="accessory">
                        {data.accessories.map((accessory) => (
                            <option key={accessory.pk} value={accessory.pk}>
                                {accessory.name} · {accessory.price}¢
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            )}
            {data.weapons?.length ? (
                <Field label="Weapon" htmlFor={`${id}-weapon`}>
                    <NativeSelect id={`${id}-weapon`} name="weapon">
                        {data.weapons.map((weapon) => (
                            <option key={weapon.pk} value={weapon.pk}>
                                {weapon.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            ) : moveToModel ? (
                <Field label="To" htmlFor={`${id}-model`}>
                    <NativeSelect id={`${id}-model`} name="miniature">
                        {data.models.map((model) => (
                            <option key={model.key} value={model.key}>
                                {model.name}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            ) : reassign ? (
                <p>There is no other model to move this equipment to.</p>
            ) : null}
        </EditDialog>
    );
}
