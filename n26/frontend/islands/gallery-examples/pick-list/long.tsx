import { StatusText } from "../../../ui";
import { PickList } from "../../../ui/PickList";
import { skill, useSkillPreview } from "./skills";

export default function Example() {
    const preview = useSkillPreview([
        {
            name: "Skills",
            caption: "",
            options: [
                skill(1, "Catfall", { picked: true, detail: "added by you" }),
                skill(3, "Dodge", { picked: true, grantedBy: "Keen-eyed" }),
                skill(9, "Sprint", {
                    picked: true,
                    fixedBecause: "bought — sell it to take it away",
                }),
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
                grouped={false}
                addedLabel=""
                save="Save skills"
                resetForm=""
            />
            {preview.summary && <StatusText>{preview.summary}</StatusText>}
        </form>
    );
}
