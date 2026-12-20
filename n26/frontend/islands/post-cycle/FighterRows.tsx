import { type ReactNode, useRef, useState } from "react";
import {
    Button,
    ButtonLink,
    Icon,
    MenuAction,
    MenuButton,
    NativeSelect,
    Text,
} from "../../ui";
import type { Choice, FighterGroup } from "./actions";
import { RecordedBy, Result } from "./ActionHistory";
import type { OpenAction } from "./ActionDialog";

export type Controls = {
    pending: string | null;
    openLink: OpenAction;
    submit: (key: string, fields: Record<string, string>) => void;
};

type Line = {
    id: string;
    action: ReactNode;
    result?: ReactNode;
    control?: ReactNode;
    centerControls?: boolean;
};

function hint(choice: Choice) {
    if (choice.earned) return "Earned action";
    if (choice.additional) return `Extra action (${choice.additional})`;
    return "";
}

function Supporting({ children }: { children: ReactNode }) {
    return (
        <Text as="div" variant="supporting">
            {children}
        </Text>
    );
}

const buttonWidth = "w-17 shrink-0 px-1! sm:w-19";

export function FighterRows({
    group,
    pending,
    submit,
    openLink,
}: Controls & { group: FighterGroup }) {
    const { fighter, drafts, results, selected, available } = group;
    const [expanded, setExpanded] = useState(false);
    const [selection, setSelection] = useState(() =>
        new URLSearchParams(location.search).get("action"),
    );
    const row = useRef<HTMLTableSectionElement>(null);
    const options = expanded ? fighter.actions : drafts.length ? [] : available;
    const choice =
        options.length === 1
            ? options[0]
            : options.find((item) => item.id === selection);
    const hasMore = options.length < fighter.actions.length;
    const used = results.length > 0 || selected.length > 0;

    function showAll(open: boolean) {
        setExpanded(open);
        if (open) setSelection(null);
        requestAnimationFrame(() =>
            row.current
                ?.querySelector<HTMLElement>(
                    open ? "select" : 'button[aria-haspopup="menu"]',
                )
                ?.focus(),
        );
    }

    const more = hasMore && (
        <MenuButton
            size="sm"
            variant="ghost"
            label={`More actions for ${fighter.name}`}
            trigger={<Icon name="ellipsis" className="size-5" tone="muted" />}
            disabled={pending !== null}
        >
            <MenuAction onClick={() => showAll(true)}>
                {used ? "Take another action" : "Take an action"}
            </MenuAction>
        </MenuButton>
    );

    const lines: Line[] = results.map((record) => ({
        id: record.id,
        action: (
            <>
                {record.action}
                {record.selectedName && ` for ${record.selectedName}`}
                {!record.selectedName &&
                    record.participation.map((detail) => (
                        <Supporting key={detail}>{detail}</Supporting>
                    ))}
                <RecordedBy record={record} />
            </>
        ),
        result: <Result record={record} openLink={openLink} />,
    }));
    const status = fighter.outOfAction;
    for (const [i, record] of selected.entries()) {
        const explanation = `Action used for ${record.action}`;
        lines.push({
            id: record.id,
            action: status ? (
                <>
                    {i === 0 && status}
                    <Supporting>{explanation}</Supporting>
                </>
            ) : (
                explanation
            ),
            result: (
                <Result
                    record={record}
                    openLink={openLink}
                    fighterId={fighter.id}
                    label={
                        record.href ? `View ${record.name}’s result` : undefined
                    }
                />
            ),
        });
    }
    if (status && !selected.length) {
        lines.push({ id: "status", action: <Supporting>{status}</Supporting> });
    }
    for (const draft of drafts) {
        lines.push({
            id: draft.id,
            centerControls: true,
            action: (
                <>
                    {draft.action}
                    <Supporting>{draft.state}</Supporting>
                </>
            ),
            control: (
                <ButtonLink
                    href={draft.href}
                    onClick={(event) => openLink(event, fighter.id)}
                    size="sm"
                    className={buttonWidth}
                    aria-label={`Resume ${draft.action} for ${fighter.name}`}
                >
                    Resume
                </ButtonLink>
            ),
        });
    }

    if (options.length) {
        const note = choice && hint(choice);
        const extra = !expanded && options.length === 1 && note;
        lines.push({
            id: "picker",
            // Keep Start level with the select when more content follows it.
            centerControls: !expanded && (!note || options.length === 1),
            action: extra ? (
                <>
                    {options[0].name}
                    <Supporting>{extra}</Supporting>
                </>
            ) : (
                <>
                    <NativeSelect
                        aria-label={`Action for ${fighter.name}`}
                        controlSize="sm"
                        className="min-w-0 max-sm:pr-6! max-sm:pl-2!"
                        value={choice?.id ?? ""}
                        disabled={pending !== null}
                        onChange={(event) =>
                            setSelection(event.currentTarget.value)
                        }
                    >
                        {options.length > 1 && (
                            <option value="" disabled>
                                Select action
                            </option>
                        )}
                        {options.map((item) => (
                            <option key={item.id} value={item.id}>
                                {item.name}
                            </option>
                        ))}
                    </NativeSelect>
                    {note && <Supporting>{note}</Supporting>}
                    {expanded && (
                        <Button
                            variant="text"
                            size="sm"
                            disabled={pending !== null}
                            onClick={() => showAll(false)}
                        >
                            Never mind
                        </Button>
                    )}
                </>
            ),
            control: (
                <Button
                    size="sm"
                    variant={expanded ? "default" : "primary"}
                    className={buttonWidth}
                    aria-label={`Start ${choice?.name ?? "action"} for ${fighter.name}`}
                    disabled={!choice || pending !== null}
                    busy={pending === choice?.key}
                    onClick={() => {
                        if (choice)
                            submit(choice.key, {
                                command: "start",
                                fighter: fighter.id,
                                action: choice.id,
                                key: choice.key,
                            });
                    }}
                >
                    Start
                </Button>
            ),
        });
    }
    if (!lines.length)
        lines.push({
            id: "unavailable",
            action: <Supporting>No actions available</Supporting>,
        });

    return (
        <tbody
            ref={row}
            id={`fighter-${fighter.id}`}
            tabIndex={-1}
            className="border-t border-box-border max-sm:block"
        >
            {lines.map((line, i) => (
                <tr
                    key={line.id}
                    className={`wrap-anywhere max-sm:grid max-sm:grid-cols-[30%_minmax(0,1fr)_auto] ${line.centerControls ? "align-middle max-sm:items-center" : "align-top"}`}
                >
                    {i === 0 && (
                        <th
                            scope="rowgroup"
                            rowSpan={lines.length}
                            className={`pt-3! pr-1! align-top whitespace-normal! max-sm:col-start-1 ${line.result ? "max-sm:row-span-2" : ""}`}
                        >
                            <Text as="div" variant="name">
                                {fighter.name}
                            </Text>
                            {fighter.profile &&
                                fighter.profile !== fighter.name && (
                                    <Supporting>{fighter.profile}</Supporting>
                                )}
                        </th>
                    )}
                    <td
                        colSpan={line.result ? 1 : 2}
                        className={`px-2! py-3! max-sm:col-start-2 max-sm:row-start-1 ${line.result ? "max-sm:pb-0!" : ""} ${i === 0 && more && line.control ? "sm:pr-10!" : ""}`}
                    >
                        {line.action}
                    </td>
                    {line.result && (
                        <td className="px-2! py-3! max-sm:col-start-2 max-sm:-col-end-1 max-sm:row-start-2 max-sm:pt-0.5! max-sm:pr-3!">
                            {line.result}
                        </td>
                    )}
                    <td
                        className={`pl-0! max-sm:col-start-3 max-sm:row-start-1 ${line.control ? "py-3!" : "pt-[5px]! pb-0!"}`}
                    >
                        <div className="flex items-start justify-end gap-1">
                            {i === 0 && more}
                            {line.control}
                        </div>
                    </td>
                </tr>
            ))}
        </tbody>
    );
}
