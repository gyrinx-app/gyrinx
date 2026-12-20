import type { BadgeMark, SvgNode } from "../../ui";
import type {
    BattleScenarioProps,
    Result,
} from "../../scenarios/BattleScenario";

type Option = { value: string; label: string; checked?: boolean };
type Choice = { label: string; errors: string[]; options: Option[] };

export type Outcome = {
    action: string;
    result: Choice & { value: string };
    winners: Choice;
    revision: string;
    errors: string[];
};

export type Participant = {
    id: string;
    href: string;
    name: string;
    colour: string;
    gangType: string;
    artwork: SvgNode | null;
    winner: boolean;
    crew: {
        href: string;
        starting: number;
        startingRating: number;
        reserve: number;
        reserveRating: number;
    } | null;
    hasCrew: boolean;
    editCrew: string;
    report: { href: string; label: string; requestKey: string } | null;
    reportLabel: string;
};

export type BattlePage = {
    task: "outcome" | "archive" | "";
    href: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    revision: number;
    title: string;
    date: string;
    campaign: string;
    breadcrumbs: { label: string; href?: string }[];
    cycle: { href: string; name: string; phase: string } | null;
    archived: boolean;
    canRestore: boolean;
    archiveHref: string;
    editHref: string;
    editorKey: string;
    outcome: Outcome | null;
    resultLabel: string;
    stake: {
        label: string;
        name: string;
        outcome: string;
        note: string;
    } | null;
    scenario: BattleScenarioProps | null;
    results: Result[];
    printUrl: string;
    viewUrl: string;
    participants: Participant[];
    recorded: {
        actor: { name: string; href: string; badge: BadgeMark | null } | null;
        date: string;
    } | null;
};

export type Action = BattlePage["task"] | "restore" | "scenario";

export function currentPage(
    value: unknown,
    page: Pick<BattlePage, "href" | "recoveryKey" | "revision">,
): value is BattlePage {
    const next = value as BattlePage | null;
    return (
        !!next &&
        next.href === page.href &&
        next.recoveryKey === page.recoveryKey &&
        !!next.requestKey &&
        typeof next.requestKey === "string" &&
        !!next.csrfToken &&
        Number.isInteger(next.revision) &&
        next.revision >= page.revision &&
        typeof next.title === "string" &&
        typeof next.archived === "boolean" &&
        Array.isArray(next.participants) &&
        next.participants.every(
            (person) =>
                typeof person?.id === "string" &&
                typeof person.name === "string" &&
                typeof person.href === "string",
        ) &&
        Array.isArray(next.breadcrumbs) &&
        next.breadcrumbs.every((item) => typeof item?.label === "string") &&
        typeof next.resultLabel === "string" &&
        Array.isArray(next.results) &&
        (next.scenario === null || Array.isArray(next.scenario?.tables)) &&
        (next.outcome === null ||
            (Array.isArray(next.outcome?.winners?.options) &&
                Array.isArray(next.outcome?.result?.options)))
    );
}

export function taskHref(page: BattlePage, action: Action) {
    if (action === "outcome") return page.outcome?.action || page.href;
    if (action === "archive") return page.archiveHref || page.href;
    return page.href;
}
