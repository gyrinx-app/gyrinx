import { useEffect, useEffectEvent, useState } from "react";
import {
    Button,
    FieldErrors,
    FormActions,
    PickBox,
    PickLegend,
    QuickSwitcher,
    type PickOption,
} from "./index";

type PickGroup = { name: string; caption: string; options: PickOption[] };

export type PickListProps = {
    /** The checkboxes' field name. */
    name: string;
    groups: PickGroup[];
    /**
     * Additional options offered by the switcher and added to the list when
     * selected.
     */
    addable: PickOption[];
    addLabel: string;
    placeholder: string;
    grouped: boolean;
    /** Heads the ticked addable options when the list is grouped. */
    addedLabel: string;
    /** Submit button label; empty hides the action buttons. */
    save: string;
    /** Form ID submitted by Reset; empty hides Reset. */
    resetForm: string;
    busy?: boolean;
    resetting?: boolean;
    disabled?: boolean;
    initialEdits?: Map<string, boolean>;
    onEditsChange?: (edits: Map<string, boolean>) => void;
    errors?: string[];
};

function isFixed(option: PickOption) {
    return Boolean(option.grantedBy || option.fixedBecause);
}

/**
 * A checkbox list with a switcher for adding options. Only checked inputs
 * submit values; the switcher updates those inputs.
 */
export function PickList({
    name,
    groups,
    addable,
    addLabel,
    placeholder,
    grouped,
    addedLabel,
    save,
    resetForm,
    busy,
    resetting,
    disabled,
    initialEdits,
    onEditsChange,
    errors,
}: PickListProps) {
    const [edits, setEdits] = useState(
        () => initialEdits ?? new Map<string, boolean>(),
    );
    const remember = useEffectEvent((next: Map<string, boolean>) =>
        onEditsChange?.(next),
    );
    useEffect(() => {
        remember(edits);
    }, [edits]);
    const offeredByKey = new Map(
        [...addable, ...groups.flatMap((group) => group.options)].map(
            (option) => [option.key, option],
        ),
    );

    // A draft holds only changes to editable options. Forget satisfied or
    // unavailable changes so an earlier selection cannot return with a later refresh.
    const currentEdits = new Map(
        [...edits].filter(([key, checked]) => {
            const option = offeredByKey.get(key);
            return option && !isFixed(option) && option.picked !== checked;
        }),
    );
    if (currentEdits.size !== edits.size) setEdits(currentEdits);

    function tick(key: string, on: boolean) {
        const option = offeredByKey.get(key);
        if (!option || isFixed(option) || disabled) return;
        setEdits((previous) => {
            const next = new Map(previous);
            if (on === option.picked) next.delete(key);
            else next.set(key, on);
            return next;
        });
    }

    const picked = (option: PickOption) =>
        currentEdits.get(option.key) ?? option.picked;
    const box = (option: PickOption) => (
        <PickBox
            key={option.key}
            option={option}
            name={name}
            checked={picked(option)}
            onChange={(on) => tick(option.key, on)}
        />
    );
    const added = addable.filter(picked);
    const offered = addable
        .filter((option) => !isFixed(option) && !picked(option))
        .map((option) => ({ label: option.name, value: option.key }));

    return (
        <fieldset disabled={disabled} className="min-w-0">
            <div className={grouped ? "space-y-4" : "flex flex-col"}>
                {groups.map((group, index) =>
                    grouped ? (
                        <fieldset key={`${group.name}-${index}`}>
                            <PickLegend
                                name={group.name}
                                caption={group.caption}
                            />
                            <div className="flex flex-col">
                                {group.options.map(box)}
                            </div>
                        </fieldset>
                    ) : (
                        group.options.map(box)
                    ),
                )}
                {grouped && addedLabel
                    ? added.length > 0 && (
                          <fieldset>
                              <PickLegend name={addedLabel} caption="" />
                              <div className="flex flex-col">
                                  {added.map(box)}
                              </div>
                          </fieldset>
                      )
                    : added.map(box)}
            </div>
            {addable.length > 0 && (
                <div className="mt-2">
                    <QuickSwitcher
                        heading={addLabel}
                        menuLabel={addLabel}
                        triggerWords={addLabel}
                        placeholder={placeholder}
                        minWidth="20rem"
                        items={offered}
                        onChoose={(key) => tick(key, true)}
                    />
                </div>
            )}
            {save && (
                <FormActions className="mt-3 border-t border-box-border pt-3">
                    {errors?.length ? <FieldErrors errors={errors} /> : null}
                    {resetForm && (
                        <Button
                            type="submit"
                            form={resetForm}
                            busy={resetting}
                            variant="subtle"
                            size="sm"
                        >
                            Reset
                        </Button>
                    )}
                    <Button
                        type="submit"
                        variant="success"
                        size="sm"
                        disabled={currentEdits.size === 0 || busy}
                        busy={busy}
                    >
                        {save}
                    </Button>
                </FormActions>
            )}
        </fieldset>
    );
}
