import { FilterMenu } from "../../../ui";

const houses = [
    { value: "goliath", label: "Goliath (HoC)" },
    { value: "escher", label: "Escher" },
    { value: "orlock", label: "Orlock" },
];

export default function Example() {
    return (
        <FilterMenu
            label="House"
            name="house"
            options={houses}
            applyLabel="Update"
            cancelLabel="Discard"
            align="start"
            onApply={() => undefined}
        />
    );
}
