import { Button, Dialog, Link, Table, Text } from "../../ui";
import type { ActionRecord, Roster } from "./actions";
import type { OpenAction } from "./ActionDialog";

export function RecordedBy({ record }: { record: ActionRecord }) {
    return record.actor ? (
        <Text as="div" variant="supporting">
            {record.status === "started" ? "Started" : "Recorded"} by{" "}
            {record.actor}
        </Text>
    ) : null;
}

export function Result({
    record,
    label,
    openLink,
    fighterId = record.fighterId,
}: {
    record: ActionRecord;
    label?: string;
    openLink: OpenAction;
    fighterId?: string;
}) {
    const description = label || record.outcome || record.state;
    if (!record.href) return description;
    return (
        <Link
            href={record.href}
            onClick={(event) => openLink(event, fighterId)}
            underline="dashed"
            aria-label={`View ${record.action} result for ${record.name}, ${description}`}
        >
            {description}
        </Link>
    );
}

export function ActionHistory({
    roster,
    close,
    openLink,
}: {
    roster: Roster;
    close: () => void;
    openLink: OpenAction;
}) {
    return (
        <Dialog
            title="Action history"
            lead={`${roster.gang} · ${roster.cycle}`}
            returnFocusId="open-action-history"
            onDismiss={close}
            onSubmit={(event) => {
                event.preventDefault();
                close();
            }}
            footer={
                <div className="flex justify-end">
                    <Button id="close-action-history" type="submit">
                        Close history
                    </Button>
                </div>
            }
        >
            {roster.records.length ? (
                <Table hover={false} className="table-fixed">
                    <thead>
                        <tr>
                            <th scope="col" className="whitespace-normal!">
                                Fighter and action
                            </th>
                            <th scope="col">Result</th>
                        </tr>
                    </thead>
                    <tbody>
                        {roster.records.map((record) => (
                            <tr
                                key={record.id}
                                className="align-top wrap-anywhere"
                            >
                                <th scope="row" className="whitespace-normal!">
                                    <Text as="div" variant="name">
                                        {record.name}
                                    </Text>
                                    {record.profile &&
                                        record.profile !== record.name && (
                                            <Text as="div" variant="supporting">
                                                {record.profile}
                                            </Text>
                                        )}
                                    <Text as="div" variant="small-strong">
                                        {record.action}
                                    </Text>
                                    {record.participation.map((detail) => (
                                        <Text
                                            key={detail}
                                            as="div"
                                            variant="supporting"
                                        >
                                            {detail}
                                        </Text>
                                    ))}
                                </th>
                                <td>
                                    {record.status === "started" ? (
                                        record.href ? (
                                            <Link
                                                href={record.href}
                                                onClick={(event) =>
                                                    openLink(
                                                        event,
                                                        record.fighterId,
                                                    )
                                                }
                                                aria-label={`Resume ${record.action} for ${record.name}`}
                                            >
                                                Resume
                                            </Link>
                                        ) : (
                                            "In progress"
                                        )
                                    ) : (
                                        <>
                                            {record.status !== "completed" && (
                                                <Text as="div" variant="strong">
                                                    {record.state}
                                                </Text>
                                            )}
                                            {(record.outcome ||
                                                record.status ===
                                                    "completed") && (
                                                <Result
                                                    record={record}
                                                    openLink={openLink}
                                                />
                                            )}
                                        </>
                                    )}
                                    <RecordedBy record={record} />
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            ) : (
                <Text variant="supporting">
                    No fighter actions have been recorded for this cycle.
                </Text>
            )}
        </Dialog>
    );
}
