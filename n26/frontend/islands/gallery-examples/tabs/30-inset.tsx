// title: Inset tabs with actions
// note: Arrows switch panels. Tab moves to the adjacent actions without changing the selected panel.
import { useState } from "react";
import { ActionMenu, ButtonLink, Icon, Tabs } from "../../../ui";

export default function Example() {
    const [selected, select] = useState("card");
    return (
        <Tabs
            label="Model panels"
            variant="inset"
            value={selected}
            onChange={select}
            tabs={[
                { id: "card", label: "Card", content: "Vex · Ganger" },
                {
                    id: "lore",
                    label: "Lore",
                    content: "Raised in the underhive.",
                },
                { id: "notes", label: "Notes", content: "Patrol at dawn." },
            ]}
            actions={
                <>
                    <ButtonLink
                        href="#picture"
                        variant="ghost"
                        size="xs"
                        aria-label="Show picture"
                    >
                        <Icon name="image" className="size-3.5" />
                    </ButtonLink>
                    <ButtonLink
                        href="#cards"
                        variant="ghost"
                        size="xs"
                        aria-label="Model cards"
                    >
                        <Icon name="layers" className="size-3.5" />
                    </ButtonLink>
                    <ButtonLink href="#equip" variant="ghost" size="xs">
                        Equip
                    </ButtonLink>
                    <ButtonLink href="#edit" variant="ghost" size="xs">
                        Edit
                    </ButtonLink>
                    <ActionMenu
                        label="More actions for Vex"
                        trigger="inline-ellipsis"
                        align="end"
                        items={[
                            "Mark as…",
                            "Clone model",
                            "Refund",
                            "Delete",
                        ].map((label) => ({
                            label,
                            href: "#",
                            tone: label === "Delete" ? "danger" : "default",
                            separatorBefore: label === "Refund",
                        }))}
                    />
                </>
            }
        />
    );
}
