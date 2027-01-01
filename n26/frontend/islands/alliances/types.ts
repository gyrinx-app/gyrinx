import type { GangFiguresData, HireGroup, ModelPreviewProps } from "../../ui";
import type { Rule } from "../../alliances/Rules";

export type Fighter = {
    line: string;
    ordinal: number;
    name: string;
    groups: HireGroup[];
};
export type Ally = {
    key: string;
    displayRevision: string;
    name: string;
    tithe: number;
    strong: boolean;
    benefits: Rule[];
    drawbacks: Rule[];
    fighters: Fighter[];
};
export type InjuryLink = { name: string; href: string; recorded?: boolean };
export type Agreement = {
    id: string;
    ally: string;
    revision: string;
    canRecruit: boolean;
    canBreak: boolean;
    choices: string[];
    members: string[];
    consequences: string[];
    injuries?: InjuryLink[];
};
export type AllianceProps = {
    gangName: string;
    gangHref: string;
    figures: GangFiguresData;
    credits: number | null;
    rating: number;
    href: string;
    commandHref: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    signInHref: string;
    mode: "offer" | "active" | "closed";
    canEdit: boolean;
    notice: string;
    allies: Ally[];
    active: Agreement | null;
    history?: InjuryLink[];
    permissionHref?: string;
    settlementHref?: string;
};

export type MemberChoice = Pick<Fighter, "line" | "ordinal"> & {
    options: string[];
};
export type Choices = Record<string, string[]>;
export type Draft = { choices: Choices; members: MemberChoice[] };
export type Question = {
    key: string;
    prompt: string;
    minimum: number;
    maximum: number;
    target_key: string;
    options: { key: string; label: string; summary: string }[];
};
export type Review = {
    questions: Question[];
    displayRevision: string;
    complete: boolean;
    revision: string;
    formationRevision: string;
    profiles: ModelPreviewProps[];
};
export type Intent = "form" | "form_and_hire" | "hire" | "break";
