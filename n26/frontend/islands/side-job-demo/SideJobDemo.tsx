import { useId, useState } from "react";
import { SideJobFields, type SideJobSet } from "../../scenarios/SideJobFields";

const sets: SideJobSet[] = [
    {
        key: "salvage",
        name: "Salvage",
        label: "Salvage",
        entries: [
            { roll: 1, name: "Recover the supply crate" },
            { roll: 2, name: "Recover the lost toolkit" },
        ],
    },
    {
        key: "recon",
        name: "Reconnaissance",
        label: "Reconnaissance",
        entries: [
            { roll: 1, name: "Scout the east gate" },
            { roll: 2, name: "Watch the crossing" },
        ],
    },
];

export function SideJobDemo() {
    const prefix = useId();
    const [picks, setPicks] = useState(["salvage-1"]);
    return (
        <SideJobFields
            prefix={prefix}
            picks={picks}
            sets={sets}
            keys={["first", "second", "third"]}
            limit={3}
            boxed
            onChange={setPicks}
        />
    );
}
