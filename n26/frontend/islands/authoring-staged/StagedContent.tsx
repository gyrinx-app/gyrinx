import { useEffect, useState } from "react";
import {
    ActionBar,
    Button,
    Checkbox,
    Dialog,
    FieldErrorSummary,
    FieldErrors,
    FormActions,
    Link,
    SectionHeading,
    StagedBadge,
    StatusText,
    Table,
    Stack,
    Text,
} from "../../ui";

type StagedRow = {
    pk: string;
    label: string;
    qualifier: string;
    url: string;
    notes: string[];
    deleteUrl: string;
};

export type StagedContentProps = {
    groups: { label: string; model: string; rows: StagedRow[] }[];
    csrfToken: string;
    action: string;
    singleAction: string;
    selected: string[];
    errors: string[];
};

export function StagedContent(props: StagedContentProps) {
    const rows = props.groups.flatMap((group) =>
        group.rows.map((row) => ({
            ...row,
            kind: group.label,
            id: `${group.model}:${row.pk}`,
        })),
    );
    const [selected, setSelected] = useState(
        () =>
            new Set(
                props.selected.filter((id) =>
                    rows.some((row) => row.id === id),
                ),
            ),
    );
    const [confirming, setConfirming] = useState(false);
    const [pending, setPending] = useState(false);
    useEffect(() => {
        function restored(event: PageTransitionEvent) {
            if (event.persisted) {
                setPending(false);
                setConfirming(false);
            }
        }
        window.addEventListener("pageshow", restored);
        return () => window.removeEventListener("pageshow", restored);
    }, []);
    const chosen = rows.filter((row) => selected.has(row.id));
    const allSelected = chosen.length === rows.length;
    const csrf = (
        <input
            type="hidden"
            name="csrfmiddlewaretoken"
            value={props.csrfToken}
        />
    );

    return (
        <Stack spacing="spacious">
            {props.errors.length > 0 && (
                <FieldErrorSummary aria-label="Staged content errors">
                    <FieldErrors errors={props.errors} />
                </FieldErrorSummary>
            )}
            {rows.length ? (
                <>
                    <ActionBar
                        trailing={
                            <Button
                                variant="primary"
                                disabled={!chosen.length}
                                onClick={() => setConfirming(true)}
                            >
                                Put selected live
                            </Button>
                        }
                    >
                        <Button
                            variant="ghost"
                            size="sm"
                            onClick={() =>
                                setSelected(
                                    new Set(
                                        allSelected
                                            ? []
                                            : rows.map((row) => row.id),
                                    ),
                                )
                            }
                        >
                            {allSelected ? "Clear selection" : "Select all"}
                        </Button>
                        <StatusText as="span">
                            {chosen.length} selected · {rows.length}{" "}
                            {rows.length === 1 ? "thing" : "things"} staged
                        </StatusText>
                    </ActionBar>
                    {props.groups.map((group) => (
                        <Stack
                            key={group.model}
                            aria-label={group.label}
                            spacing="roomy"
                            as="section"
                        >
                            <SectionHeading level={2}>
                                {group.label}
                            </SectionHeading>
                            <Table>
                                <tbody>
                                    {group.rows.map((row) => {
                                        const id = `${group.model}:${row.pk}`;
                                        const name = `${row.label}${row.qualifier ? ` — ${row.qualifier}` : ""}`;
                                        return (
                                            <tr key={id}>
                                                <td className="w-0 pr-0">
                                                    <Checkbox
                                                        aria-label={`Select ${name}`}
                                                        checked={selected.has(
                                                            id,
                                                        )}
                                                        onChange={(event) => {
                                                            const checked =
                                                                event.target
                                                                    .checked;
                                                            setSelected(
                                                                (previous) => {
                                                                    const next =
                                                                        new Set(
                                                                            previous,
                                                                        );
                                                                    if (checked)
                                                                        next.add(
                                                                            id,
                                                                        );
                                                                    else
                                                                        next.delete(
                                                                            id,
                                                                        );
                                                                    return next;
                                                                },
                                                            );
                                                        }}
                                                    />
                                                </td>
                                                <td className="whitespace-nowrap">
                                                    {row.url ? (
                                                        <Link href={row.url}>
                                                            {row.label}
                                                        </Link>
                                                    ) : (
                                                        row.label
                                                    )}
                                                    {row.qualifier &&
                                                        ` — ${row.qualifier}`}{" "}
                                                    <StagedBadge />
                                                </td>
                                                <td className="w-full">
                                                    <Text
                                                        as="span"
                                                        variant="muted"
                                                    >
                                                        {row.notes.join(" · ")}
                                                    </Text>
                                                </td>
                                                <td className="whitespace-nowrap text-right">
                                                    <div className="flex items-center justify-end gap-3">
                                                        {row.deleteUrl && (
                                                            <Link
                                                                href={
                                                                    row.deleteUrl
                                                                }
                                                                tone="danger"
                                                            >
                                                                <Text
                                                                    as="span"
                                                                    variant="small"
                                                                >
                                                                    Delete…
                                                                </Text>
                                                            </Link>
                                                        )}
                                                        <form
                                                            method="post"
                                                            action={
                                                                props.singleAction
                                                            }
                                                        >
                                                            {csrf}
                                                            <input
                                                                type="hidden"
                                                                name="act"
                                                                value="put_live"
                                                            />
                                                            <input
                                                                type="hidden"
                                                                name="model"
                                                                value={
                                                                    group.model
                                                                }
                                                            />
                                                            <input
                                                                type="hidden"
                                                                name="pk"
                                                                value={row.pk}
                                                            />
                                                            <Button
                                                                type="submit"
                                                                size="sm"
                                                                variant="ghost"
                                                            >
                                                                Put live
                                                            </Button>
                                                        </form>
                                                    </div>
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </Table>
                        </Stack>
                    ))}
                </>
            ) : (
                <Text variant="supporting">
                    Nothing is staged. New content is staged when you create it
                    with the Staged switch on, or import it with “Stage new
                    content” switched on.
                </Text>
            )}
            {confirming && (
                <Dialog
                    title="Put selected content live?"
                    lead="Players will be able to select this content."
                    pending={pending}
                    onDismiss={() => setConfirming(false)}
                    onSubmit={(event) => {
                        if (pending) {
                            event.preventDefault();
                            return;
                        }
                        event.currentTarget.action = props.action;
                        event.currentTarget.method = "post";
                        setPending(true);
                    }}
                >
                    {csrf}
                    <input
                        type="hidden"
                        name="selection"
                        value={JSON.stringify(chosen.map((row) => row.id))}
                    />
                    <Text
                        as="ul"
                        variant="small"
                        className="max-h-80 space-y-2 overflow-y-auto"
                    >
                        {chosen.map((row) => (
                            <li key={row.id}>
                                {row.label}
                                {row.qualifier && ` — ${row.qualifier}`}{" "}
                                <Text as="span" variant="muted">
                                    ({row.kind})
                                </Text>
                            </li>
                        ))}
                    </Text>
                    <FormActions>
                        <Button
                            variant="ghost"
                            disabled={pending}
                            onClick={() => setConfirming(false)}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="submit"
                            variant="success"
                            disabled={pending}
                        >
                            Put {chosen.length} live
                        </Button>
                    </FormActions>
                </Dialog>
            )}
        </Stack>
    );
}
