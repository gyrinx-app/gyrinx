import { useState } from "react";
import {
    Button,
    Dialog,
    Field,
    FieldErrorSummary,
    FormActions,
    InlineGroup,
    NativeSelect,
} from "../../ui";

export type ScenarioRerollProps = {
    title: string;
    action: string;
    cancelUrl: string;
    fields: [string, string][];
    sets: { value: string; label: string }[];
    set: string;
};

export function ScenarioReroll({
    page,
    loading,
    error,
    errors,
    onChange,
    onReroll,
    onDismiss,
}: {
    page: ScenarioRerollProps;
    loading: boolean;
    error: string;
    errors: string[];
    onChange: () => void;
    onReroll: (href: string) => void;
    onDismiss: () => void;
}) {
    const [set, select] = useState(page.set);
    return (
        <Dialog
            title={page.title}
            lead="Choose the set to roll on. The other components stay the same."
            onDismiss={onDismiss}
            pending={loading}
            onSubmit={(event) => {
                event.preventDefault();
                const params = new URLSearchParams(page.fields);
                params.set("reroll_set", set);
                onReroll(page.action + "?" + params.toString());
            }}
            footer={
                <FormActions
                    issueCount={errors.length}
                    className="border-t border-box-border pt-5"
                >
                    {error && (
                        <FieldErrorSummary
                            aria-label="Scenario errors"
                            messages={[[error]]}
                        />
                    )}
                    <InlineGroup>
                        <Button
                            type="button"
                            variant="ghost"
                            onClick={onDismiss}
                            disabled={loading}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="submit"
                            variant="success"
                            busy={loading}
                            disabled={loading}
                        >
                            Reroll
                        </Button>
                    </InlineGroup>
                </FormActions>
            }
        >
            <Field label="Side job set" htmlFor="reroll-set" errors={errors}>
                <NativeSelect
                    id="reroll-set"
                    name="reroll_set"
                    value={set}
                    disabled={loading}
                    onChange={(e) => {
                        onChange();
                        select(e.target.value);
                    }}
                >
                    {page.sets.map((s) => (
                        <option key={s.value} value={s.value}>
                            {s.label}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
        </Dialog>
    );
}
