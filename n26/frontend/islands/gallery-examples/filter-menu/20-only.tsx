import { FilterMenu } from "../../../ui";

const statuses = [
    { value: "active", label: "Active" },
    { value: "campaign", label: "In a campaign" },
    { value: "retired", label: "Retired" },
    { value: "draft", label: "Draft" },
];

export default function Example() {
    return (
        <FilterMenu
            label="Status"
            name="status"
            options={statuses}
            onApply={() => undefined}
        />
    );
}
