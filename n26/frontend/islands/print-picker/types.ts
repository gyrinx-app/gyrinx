import type { FormErrors } from "../../http/command";
import type { BadgeMark } from "../../ui";
import type { Picked, PrintPickerProps } from "./PrintPicker";

export type Values = {
    setup_name: string;
    include_header: boolean;
    include_notes: boolean;
    include_stash: boolean;
    orientation: "landscape" | "portrait";
};

export type SavedSetup = {
    id: string;
    name: string;
    href: string;
    printHref: string;
    revision: string;
    count: number;
    header: boolean;
    stash: boolean;
    notes: boolean;
    orientation: Values["orientation"];
};

export type PrintSetupProps = PrintPickerProps & {
    gangName: string;
    gangHref: string;
    owner: { name: string; href: string; badge: BadgeMark | null } | null;
    lead: string;
    here: string;
    printHref: string;
    canSave: boolean;
    viewerKey: string;
    csrfToken: string;
    saved: SavedSetup[];
    config: string;
    revision: string;
    scratchRevision: string;
    values: Values;
    errors: FormErrors;
    initialFocus?: {
        name: string;
        value: string;
        start: number | null;
        end: number | null;
    };
};

export type Draft = {
    values: Values;
    models: PrintPickerProps["models"];
    picked: Picked;
    revision: string;
    scratchRevision: string;
};

export type Editor = {
    initial: PrintSetupProps;
    drafts: Map<string, Draft>;
    open: (next: PrintSetupProps, focus: boolean) => void;
    focusEditor: boolean;
};
