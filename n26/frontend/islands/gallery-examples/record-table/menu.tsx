import {
    GangListRow,
    RecordIndex,
    type ManagedGang,
} from "../../../ui/RecordListing";
import examples from "./gangs.json";
import shield from "./shield.json";

const gangs: ManagedGang[] = examples.map((gang) => ({
    ...gang,
    href: "#",
    editHref: "#",
    printHref: "#",
    campaignName: "",
    campaignHref: "",
    artwork: gang.type === "Goliath (HoC)" ? shield : null,
    colour: gang.colour ? `var(--color-${gang.colour}-500)` : "",
    wealth: gang.rating + gang.credits + gang.equipment,
}));

const types = [...new Set(gangs.map((gang) => gang.type))];

export default function Example() {
    return (
        <RecordIndex
            filters={{
                action: "",
                query: "",
                noun: "gangs",
                singular: "gang",
                typeOptions: types.map((type) => ({
                    value: type,
                    label: type,
                })),
            }}
            rows={gangs}
            renderRow={(gang) => <GangListRow layout="menu" gang={gang} />}
            empty={{
                matched: "No gangs match that. Try a shorter search.",
                none: "No gangs yet — ",
                action: "Create one",
                href: "#",
            }}
        />
    );
}
