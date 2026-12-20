import type { EquipmentReplacementPreview } from "../../ui/equipmentPrice";
import type { ComponentProps } from "react";
import type {
    AlertTone,
    EquipmentChoice,
    GangFiguresData,
    QuickSwitcherProps,
    RichTextNode,
    UserLink,
} from "../../ui";
import type { ActionMenuItem } from "../../ui/ActionMenu";
import type { CardChoiceControl } from "../../ui/ModelPreview";
import type { ModelCardData } from "../../ui/ModelCard";
import type { ModelScreenTab } from "../../ui/ModelScreenTabs";
import type { PickListProps } from "../../ui/PickList";
import type { RichTextFieldProps } from "../../ui/RichTextField";
import type { FighterActivityData } from "./Activity";
import type { DepartureData } from "../../departure/DepartureDialog";
import type { StatusDialogData } from "../../ui/StatusDialog";

export type EditSection = "notes" | "lore" | "picture" | "details";

export type Notice = { text: string; tone: AlertTone };

export type StatInput = {
    name: string;
    label: string;
    description: string;
    value: string;
    placeholder: string;
    highlighted: boolean;
    firstOfGroup: boolean;
    error: string;
};

export type RatingDialogData = {
    review: string;
    value: string;
    errors: string[];
    formErrors: string[];
    description: string;
    actionUrl: string;
    defaultRating: number;
    hasOverride: boolean;
};

export type RenameDialogData = {
    review: string;
    name: string;
    value: string;
    errors: string[];
    actionUrl: string;
};

export type CounterDialogData = {
    assignment: string;
    name: string;
    value: number;
    recorded: number;
    minimum: number;
    maximum: number;
};

export type EquipmentDialogData = {
    review?: string;
    assignment: string;
    kind: string;
    title: string;
    lead: string;
    name: string;
    submit_label: string;
    submit_variant: string;
    keepable?: string;
    keep_label?: string;
    keep_detail?: string;
    sell_all_label?: string;
    sell_all_detail?: string;
    models: { key: string; name: string }[];
    weapons?: { pk: string; label: string }[];
    accessories?: { pk: string; name: string; price: number }[];
    choices: EquipmentChoice[];
    pricePreview: EquipmentReplacementPreview | null;
};

export type TextConflict = {
    revision: string;
    value: string;
    content: RichTextNode[];
};

export type FighterEditProps = {
    id: string;
    gangId: string;
    gangName: string;
    gangHref: string;
    name: string;
    role: string;
    owner: ComponentProps<typeof UserLink>;
    card: ModelCardData;
    tabs: ModelScreenTab[];
    switcher: QuickSwitcherProps;
    menu: ActionMenuItem[];
    figures: GangFiguresData;
    notes: RichTextFieldProps;
    lore: RichTextFieldProps;
    editRevisions: Record<EditSection, string>;
    picture: { imageUrl: string; ratio: string; maxPx: number };
    stats: StatInput[];
    skills:
        | (PickListProps & {
              tabs: ModelScreenTab[];
              tab: string;
              empty: boolean;
          })
        | null;
    subtypes: PickListProps | null;
    rules: PickListProps | null;
    dismissed: CardChoiceControl[];
    activity: FighterActivityData;
    renameDialog: RenameDialogData | null;
    ratingDialog: RatingDialogData | null;
    equipmentDialog: EquipmentDialogData | null;
    statusDialog: StatusDialogData | null;
    departureDialog?: DepartureData | null;
    counterDialog: CounterDialogData | null;
    csrfToken: string;
    recoveryKey: string;
    navigationKey: string;
    here: string;
    signInHref: string;
};
