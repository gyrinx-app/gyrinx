import { useEffect, useState } from "react";
import {
    Alert,
    Button,
    ButtonLink,
    Dialog,
    FormActions,
    StatusText,
} from "../../ui";
import {
    CampaignLabelPicker,
    type LabelPage,
} from "../../ui/CampaignLabelPicker";
import type { CampaignGangsProps, LabelColumn } from "./table";

type Editor = {
    href: string;
    focusId: string;
    column: LabelColumn;
    onPending: (value: boolean) => void;
    onDismiss: () => void;
    onUpdated: (table: CampaignGangsProps, notice: string) => void;
};

export function LabelEditor(props: Editor) {
    const [page, setPage] = useState<LabelPage>();
    const [failed, setFailed] = useState(false);
    useEffect(() => {
        const controller = new AbortController();
        const url = new URL(props.href, location.href);
        url.searchParams.set("display", "table");
        async function read() {
            try {
                const response = await fetch(url.pathname + url.search, {
                    headers: { Accept: "application/json" },
                    redirect: "error",
                    cache: "no-store",
                    signal: controller.signal,
                });
                if (!response.ok) throw new Error();
                const data = await response.json();
                if (
                    !data?.requestKey ||
                    !data.revision ||
                    !data.commandHref ||
                    data.back !== url.searchParams.get("return") ||
                    !Array.isArray(data.offer?.groups)
                )
                    throw new Error();
                if (!controller.signal.aborted) setPage(data);
            } catch {
                if (!controller.signal.aborted) setFailed(true);
            }
        }
        void read();
        return () => controller.abort();
    }, [props.href]);
    if (page)
        return (
            <CampaignLabelPicker
                page={page}
                focusId={props.focusId}
                colours={props.column.colours}
                onPending={props.onPending}
                onDismiss={props.onDismiss}
                onUpdated={(table, notice) => {
                    if (!tableFor(table, page.back)) return false;
                    props.onUpdated(table, notice);
                    return true;
                }}
                reviewTarget={(table) =>
                    tableFor(table, page.back)
                        ? () =>
                              props.onUpdated(
                                  table,
                                  "Check the latest choices before editing again.",
                              )
                        : page.back
                }
            />
        );
    return (
        <Dialog
            title={props.column.label}
            returnFocusId={props.focusId}
            onDismiss={props.onDismiss}
            onSubmit={(event) => event.preventDefault()}
        >
            {failed ? (
                <Alert tone="warning" dismissible={false}>
                    Could not load this label. It may have changed.
                </Alert>
            ) : (
                <StatusText>Loading label…</StatusText>
            )}
            <FormActions>
                <Button variant="ghost" onClick={props.onDismiss}>
                    Cancel
                </Button>
                {failed && (
                    <ButtonLink
                        variant="primary"
                        href={new URL(
                            props.href,
                            location.href,
                        ).searchParams.get("return")!}
                    >
                        Review campaign
                    </ButtonLink>
                )}
            </FormActions>
        </Dialog>
    );
}

function tableFor(value: unknown, back: string): value is CampaignGangsProps {
    const table = value as CampaignGangsProps | undefined;
    return (
        !!table?.href &&
        new URL(table.href, location.href).pathname ===
            new URL(back, location.href).pathname &&
        Array.isArray(table.gangs) &&
        Array.isArray(table.counters) &&
        Array.isArray(table.labels)
    );
}
