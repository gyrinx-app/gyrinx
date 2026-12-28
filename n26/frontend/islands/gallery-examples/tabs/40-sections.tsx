// title: Gang sections
// note: Each tab shows one card. Switching tabs keeps each card's state.
// layout: full
import { useState } from "react";
import { Tabs } from "../../../ui";

export default function Example() {
    const [selected, select] = useState("roster");
    return (
        <div className="flex flex-col gap-4">
            <Tabs
                label="Gang sections"
                variant="sections"
                value={selected}
                onChange={select}
                tabs={[
                    { id: "roster", label: "Roster", content: "Vex · Ganger" },
                    { id: "info", label: "Info", content: "House Goliath" },
                    { id: "stash", label: "Stash", content: "Stub gun" },
                    {
                        id: "actions",
                        label: "Actions",
                        content: "Visit the Trading Post",
                    },
                    {
                        id: "campaign",
                        label: "Campaign",
                        content: "Dust Falls",
                    },
                ]}
            />
        </div>
    );
}
