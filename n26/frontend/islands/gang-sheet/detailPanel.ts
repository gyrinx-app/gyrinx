import type { LabelPage } from "../../ui/CampaignLabelPicker";
import type { CounterAdjustmentProps } from "../../ui/CounterAdjustment";
import { localHref, type Sheet } from "./sheet";

export type DetailPanel =
    | { kind: "counter"; page: CounterAdjustmentProps }
    | { kind: "label"; page: LabelPage };

export function detailId(
    sheet: Sheet,
    kind: "label" | "counter",
    href: string,
) {
    for (const part of sheet.campaign?.rows.flatMap((row) => row.parts) ?? []) {
        if (
            kind === "counter" &&
            part.kind === "counter" &&
            part.adjustHref === href
        )
            return part.assignment;
        if (
            kind === "label" &&
            part.kind === "choice" &&
            !part.holding &&
            part.control.href === href
        )
            return part.control.key;
    }
    return "";
}

type Target = { kind: "counter" | "label"; href: string; id: string };
export function detailTarget(sheet: Sheet, url: URL): Target | null {
    for (const part of sheet.campaign?.rows.flatMap((row) => row.parts) ?? []) {
        if (
            part.kind === "counter" &&
            part.adjustHref &&
            url.searchParams.get("counter") === part.assignment
        )
            return {
                kind: "counter",
                href: part.adjustHref,
                id: part.assignment,
            };
        if (
            part.kind === "choice" &&
            part.control.href &&
            !part.holding &&
            url.searchParams.get("label") === part.control.key
        )
            return {
                kind: "label",
                href: part.control.href,
                id: part.control.key,
            };
    }
    return null;
}

export function validateDetail(
    sheet: Sheet,
    item: Target,
    raw: unknown,
): DetailPanel {
    if (item.kind === "counter") {
        const data = raw as CounterAdjustmentProps;
        const props = data?.page;
        if (
            props?.requestKey &&
            props.recoveryKey &&
            props.back === sheet.href &&
            props.csrfToken &&
            typeof props.title === "string" &&
            props.action === new URL(item.href, location.href).pathname &&
            Number.isInteger(data.value) &&
            Number.isInteger(data.recorded) &&
            Array.isArray(data.errors)
        ) {
            return { kind: "counter", page: data };
        }
    } else {
        const data = raw as LabelPage;
        if (
            data?.requestKey &&
            data.recoveryKey &&
            data.csrfToken &&
            data.commandHref?.startsWith("/") &&
            localHref(data.commandHref) &&
            typeof data.title === "string" &&
            data.revision &&
            (data.back === sheet.href ||
                data.back === `${sheet.href}#campaign`) &&
            typeof data.offer?.takesSeveral === "boolean" &&
            Array.isArray(data.offer.groups) &&
            data.offer.groups.every(
                (group) =>
                    Array.isArray(group?.options) &&
                    group.options.every(
                        (option) =>
                            typeof option?.key === "string" &&
                            typeof option.name === "string",
                    ),
            )
        ) {
            return { kind: "label", page: data };
        }
    }
    throw new Error("This detail has changed");
}
