import { PageHeader, QuickSwitcher } from "../../../ui";

export default function Example() {
    return (
        <PageHeader
            title="Categories"
            lead="Where a thing sits in the trading post."
            trailing={
                <QuickSwitcher
                    heading="Kinds of content"
                    menuLabel="Switch to another kind of content"
                    placeholder="Search kinds"
                    current="#categories"
                    items={[
                        { label: "Categories", href: "#categories" },
                        { label: "Sections", href: "#sections" },
                        { label: "Weapons", href: "#weapons" },
                        { label: "Wargear", href: "#wargear" },
                    ]}
                />
            }
        />
    );
}
