type Label = { name: string; profile: string };

export type Choice = {
    id: string;
    name: string;
    key: string;
    available: boolean;
    additional: string;
    earned: boolean;
};

export type Fighter = Label & {
    id: string;
    outOfAction: string;
    actions: Choice[];
};

export type Draft = Label & {
    id: string;
    fighterId: string;
    action: string;
    state: string;
    href: string;
};

export type ActionRecord = Draft & {
    participation: string[];
    actor: string;
    selectedName: string;
    usesActionOf: string;
    outcome: string;
    status: string;
};

export type Roster = {
    gang: string;
    cycle: string;
    fighters: Fighter[];
    records: ActionRecord[];
    otherDrafts: Draft[];
};

export type FighterGroup = {
    fighter: Fighter;
    results: ActionRecord[];
    selected: ActionRecord[];
    drafts: Draft[];
    available: Choice[];
};

// Keep full history in server order, including departed fighters and undone
// actions. Only active records affect the current roster.
export function groupActions({ fighters, records, otherDrafts }: Roster) {
    const groups = new Map<string, FighterGroup>();
    for (const fighter of fighters) {
        groups.set(fighter.id, {
            fighter,
            results: [],
            selected: [],
            drafts: [],
            available: fighter.actions.filter(
                (action) => action.available && !fighter.outOfAction,
            ),
        });
    }
    for (const record of records) {
        const group = groups.get(record.fighterId);
        if (record.status === "started") {
            if (record.href)
                group?.drafts.push({ ...record, state: "In progress" });
        } else if (record.status !== "undone") {
            group?.results.push(record);
            groups.get(record.usesActionOf)?.selected.push(record);
        }
    }
    for (const draft of otherDrafts)
        groups.get(draft.fighterId)?.drafts.push(draft);
    const active: FighterGroup[] = [];
    const resting: FighterGroup[] = [];
    const idle: string[] = [];
    for (const group of groups.values()) {
        const { fighter, results, selected, drafts } = group;
        if (!(
            fighter.actions.length ||
            drafts.length ||
            results.length ||
            selected.length
        )) {
            idle.push(fighter.name);
        } else if (fighter.outOfAction) resting.push(group);
        else active.push(group);
    }
    return { active, resting, idle };
}
