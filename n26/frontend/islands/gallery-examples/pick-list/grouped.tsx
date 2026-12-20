import { StatusText } from "../../../ui";
import { PickList } from "../../../ui/PickList";
import { skill, useSkillPreview } from "./skills";

export default function Example() {
    const preview = useSkillPreview([
        {
            name: "Agility",
            caption: "Primary",
            options: [
                skill(1, "Catfall", { picked: true }),
                skill(2, "Clamber"),
                skill(3, "Dodge", { picked: true, grantedBy: "Keen-eyed" }),
            ],
        },
        {
            name: "Savant",
            caption: "Secondary",
            options: [
                skill(4, "Connected"),
                skill(5, "Fixer", { detail: "usable by Leaders only" }),
            ],
        },
    ]);
    return (
        <form onSubmit={preview.save}>
            <PickList
                name="skills"
                groups={preview.groups}
                addable={preview.addable}
                addLabel="Add a skill"
                placeholder="Search skills"
                grouped
                addedLabel="From other sets"
                save="Save skills"
                resetForm=""
            />
            {preview.summary && <StatusText>{preview.summary}</StatusText>}
        </form>
    );
}
