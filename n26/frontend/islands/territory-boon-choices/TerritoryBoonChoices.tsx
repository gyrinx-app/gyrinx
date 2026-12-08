import { useId, useState } from "react";
import {
    Button,
    Stack,
    Text,
    ButtonLink,
    FieldErrors,
    FormActions,
    RadioOption,
    FormSection,
    IncomeTooltip,
    type IncomeTooltipProps,
    CardControlsContext,
    ChoiceDismiss,
    type CardChoiceControl,
} from "../../ui";

export type TerritoryBoonChoicesProps = {
    detailUrl: string;
    details: {
        kind: string;
        catalogue: string;
        holder: string;
        holderHref: string;
        created: string;
        income: IncomeTooltipProps;
    };
    otherChoices: {
        label: string;
        choices: (CardChoiceControl & { chosen: string; dismissed: boolean })[];
    }[];
    groups: {
        key: string;
        label: string;
        selected: string;
        options: {
            value: string;
            label: string;
            description: string;
            disabled: boolean;
        }[];
    }[];
    showLabels?: boolean;
    effects: { name: string; text: string }[];
    saveUrl: string;
    csrfToken: string;
    snapshot: string;
};

export class BoonRefreshRequired extends Error {}
export class BoonSaveUncertain extends Error {
    constructor() {
        super("The save could not be confirmed. Retry to check your choices.");
    }
}

export function TerritoryBoonChoices(
    initial: TerritoryBoonChoicesProps & {
        onSave: (
            values: Record<string, string>,
            current: TerritoryBoonChoicesProps,
        ) => Promise<{ editor: TerritoryBoonChoicesProps; message: string }>;
        onRefresh: () => Promise<TerritoryBoonChoicesProps>;
    },
) {
    const [props, setProps] = useState<TerritoryBoonChoicesProps>(initial);
    const id = useId();
    const showLabels = props.showLabels ?? props.groups.length > 1;
    const original = Object.fromEntries(
        props.groups.map((group) => [group.key, group.selected]),
    );
    const [selected, setSelected] = useState(original);
    const [pending, setPending] = useState(false);
    const [error, setError] = useState("");
    const [recovery, setRecovery] = useState<"refresh" | "retry" | null>(null);
    const needsRefresh = recovery === "refresh";
    const dirty = props.groups.some(
        (group) => selected[group.key] !== original[group.key],
    );
    function apply(editor: TerritoryBoonChoicesProps) {
        setRecovery(null);
        setProps(editor);
        setSelected(
            Object.fromEntries(
                editor.groups.map((group) => [group.key, group.selected]),
            ),
        );
        setError("");
    }
    async function refresh() {
        setPending(true);
        try {
            apply(await initial.onRefresh());
        } catch (failure) {
            setError(
                failure instanceof Error
                    ? failure.message
                    : "Could not load choices.",
            );
        } finally {
            setPending(false);
        }
    }
    async function save() {
        if (!dirty || pending || needsRefresh) return;
        setPending(true);
        setError("");
        try {
            const result = await initial.onSave(
                Object.fromEntries(
                    props.groups
                        .filter(
                            (group) =>
                                selected[group.key] !== original[group.key],
                        )
                        .map((group) => [group.key, selected[group.key]]),
                ),
                props,
            );
            apply(result.editor);
            window.dispatchEvent(
                new CustomEvent("toast", {
                    detail: {
                        message: result.message,
                        variant: "success",
                        duration: 4000,
                    },
                }),
            );
        } catch (failure) {
            setRecovery(
                failure instanceof BoonRefreshRequired
                    ? "refresh"
                    : failure instanceof BoonSaveUncertain
                      ? "retry"
                      : recovery,
            );
            setError(
                failure instanceof Error
                    ? failure.message
                    : "Could not save boons. Try again.",
            );
        } finally {
            setPending(false);
        }
    }
    const details = props.details;
    return (
        <Stack spacing="page">
            <FormSection boxed title="Details">
                <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                        <dt>Asset type</dt>
                        <dd>{details.kind}</dd>
                    </div>
                    {details.catalogue && (
                        <div>
                            <dt>Catalogue entry</dt>
                            <dd>{details.catalogue}</dd>
                        </div>
                    )}
                    <div>
                        <dt>Held by</dt>
                        <dd>
                            <a className="underline" href={details.holderHref}>
                                {details.holder}
                            </a>
                        </dd>
                    </div>
                    <div>
                        <dt>Income</dt>
                        <dd>
                            <IncomeTooltip {...details.income} />
                        </dd>
                    </div>
                </dl>
                <Text variant="supporting">
                    Added to the campaign {details.created}.
                </Text>
            </FormSection>
            <div id="n26-territory-boons">
                <FormSection boxed title="Boons">
                    <form
                        onSubmit={(event) => {
                            event.preventDefault();
                            void save();
                        }}
                    >
                        <div className="divide-y divide-box-border">
                            {props.groups.map((group, index) => (
                                <div
                                    key={group.key}
                                    className={
                                        showLabels
                                            ? "grid min-w-0 gap-2 py-3 first:pt-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] sm:gap-4"
                                            : "min-w-0 py-3 first:pt-0"
                                    }
                                >
                                    <div
                                        id={`${id}-group-${index}`}
                                        className={
                                            showLabels
                                                ? "pt-2 text-sm font-medium"
                                                : "sr-only"
                                        }
                                    >
                                        {group.label}
                                    </div>
                                    <fieldset
                                        aria-labelledby={`${id}-group-${index}`}
                                        disabled={pending || recovery !== null}
                                        className="min-w-0"
                                    >
                                        {group.options.map((option) => (
                                            <RadioOption
                                                key={option.value}
                                                name={`choice_${group.key}`}
                                                value={option.value}
                                                label={option.label}
                                                description={option.description}
                                                checked={
                                                    selected[group.key] ===
                                                    option.value
                                                }
                                                disabled={option.disabled}
                                                onChange={() => {
                                                    setError("");
                                                    setSelected((previous) => ({
                                                        ...previous,
                                                        [group.key]:
                                                            option.value,
                                                    }));
                                                }}
                                            />
                                        ))}
                                    </fieldset>
                                </div>
                            ))}
                        </div>
                        {props.effects.length > 0 && (
                            <div className="space-y-2 border-t border-box-border pt-3">
                                {props.effects.map((effect, index) => (
                                    <p
                                        key={`${index}-${effect.name}`}
                                        className="text-sm"
                                    >
                                        <span className="text-muted">
                                            {effect.name}
                                        </span>{" "}
                                        {effect.text}
                                    </p>
                                ))}
                            </div>
                        )}
                        {error && (
                            <div role="alert" className="mt-3">
                                <FieldErrors errors={[error]} />
                                {needsRefresh && (
                                    <Button
                                        type="button"
                                        variant="default"
                                        disabled={pending}
                                        onClick={refresh}
                                    >
                                        Load latest choices
                                    </Button>
                                )}
                            </div>
                        )}
                        <FormActions className="border-t border-box-border pt-3">
                            <Button
                                type="submit"
                                variant="success"
                                size="sm"
                                disabled={!dirty || pending || needsRefresh}
                            >
                                {pending
                                    ? "Saving…"
                                    : recovery === "retry"
                                      ? "Retry save"
                                      : "Save"}
                            </Button>
                        </FormActions>
                    </form>
                    <CardControlsContext.Provider
                        value={{ csrfToken: props.csrfToken, frozen: false }}
                    >
                        {props.otherChoices.map((row) => (
                            <div key={row.label}>
                                <b>{row.label}</b>
                                {row.choices.map((choice) => (
                                    <div key={choice.key}>
                                        {choice.dismissed ? (
                                            "Dismissed"
                                        ) : choice.href ? (
                                            <ButtonLink
                                                href={choice.href}
                                                className="max-w-full whitespace-normal! text-left"
                                            >
                                                {choice.resolved
                                                    ? choice.chosen
                                                    : choice.followsStatus
                                                      ? "Resolve →"
                                                      : "Choose"}
                                            </ButtonLink>
                                        ) : (
                                            choice.chosen || "—"
                                        )}
                                        <ChoiceDismiss choice={choice} />
                                    </div>
                                ))}
                            </div>
                        ))}
                    </CardControlsContext.Provider>
                </FormSection>
            </div>
        </Stack>
    );
}
