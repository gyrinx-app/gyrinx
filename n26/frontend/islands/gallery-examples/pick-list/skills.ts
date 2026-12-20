import { useState, type FormEvent } from "react";
import type { PickOption } from "../../../ui";
import type { PickListProps } from "../../../ui/PickList";
import names from "./skills.json";

export function skill(
    id: number,
    name: string,
    details: Partial<PickOption> = {},
): PickOption {
    return {
        key: `library.skill:${id}`,
        name,
        detail: "",
        grantedBy: "",
        fixedBecause: "",
        picked: false,
        ...details,
    };
}

const otherSkills = names.map((name, index) => skill(100 + index, name));

// Only the preview saves locally. A player page gets fresh choices from Django.
export function useSkillPreview(groups: PickListProps["groups"]) {
    const [submitted, setSubmitted] = useState<FormData | null>(null);
    const picked = submitted?.getAll("skills");
    function current(option: PickOption) {
        if (!picked || option.grantedBy || option.fixedBecause) return option;
        return { ...option, picked: picked.includes(option.key) };
    }
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setSubmitted(new FormData(event.currentTarget));
    }
    const choices = groups.map((group) => ({
        ...group,
        options: group.options.map(current),
    }));
    const addable = otherSkills.map(current);
    const count = [
        ...choices.flatMap((group) => group.options),
        ...addable,
    ].filter((option) => option.picked).length;
    return {
        groups: choices,
        addable,
        save,
        summary:
            submitted &&
            `Last save in this example included ${count} ${count === 1 ? "skill" : "skills"}.`,
    };
}
