import { ActionBar, ActionMenu, ButtonLink } from "../../../ui";

export default function Example() {
    return (
        <ActionBar surface={false} spaced={false}>
            <ButtonLink size="sm" variant="primary" href="#">
                Hire fighters
            </ButtonLink>
            <div
                role="group"
                className="n26-button-group inline-flex items-stretch"
            >
                <ButtonLink size="sm" href="#">
                    Edit
                </ButtonLink>
                <ButtonLink size="sm" href="#">
                    Print
                </ButtonLink>
                <ActionMenu
                    label="More actions"
                    align="end"
                    items={["Gang tactics", "Notes", "Lore"].map((label) => ({
                        label,
                        href: "#",
                        tone: "default",
                        separatorBefore: false,
                    }))}
                />
            </div>
        </ActionBar>
    );
}
