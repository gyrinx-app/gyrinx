import { Pagination } from "../../../ui";

export default function Example() {
    return (
        <Pagination
            pages={{
                previous: "#",
                next: "#",
                label: "",
                numbers: [
                    { elided: false, label: 1, href: "#" },
                    { elided: false, label: 2, current: true },
                    { elided: false, label: 3, href: "#" },
                    { elided: true },
                    { elided: false, label: 12, href: "#" },
                ],
            }}
        />
    );
}
