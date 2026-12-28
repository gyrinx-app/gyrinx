import { CardChoice, type CardChoiceControl } from "../../../ui";

const open: CardChoiceControl = {
    key: "territory",
    label: "Territory",
    href: "#",
    back: "",
    dismissHref: "",
    restoreHref: "",
    resolved: false,
    full: false,
    several: false,
    followsStatus: false,
};

export default function Example() {
    return (
        <>
            <CardChoice
                choice={{
                    ...open,
                    key: "skills",
                    label: "Skill trees",
                    resolved: true,
                    full: true,
                }}
                value="Ferocity, Brawn, Cunning"
            />
            <CardChoice choice={open} />
            <CardChoice
                choice={{
                    ...open,
                    key: "alliance",
                    label: "Alliance",
                    href: "",
                }}
            />
        </>
    );
}
