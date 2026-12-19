import { Pagination } from "../../../ui";

export default function Example() {
    return (
        <Pagination
            pages={{
                previous: "?page=3",
                next: "?page=5",
                label: "",
                numbers: [1, 2, 3, 4, 5, null, 10].map((page) =>
                    page === null
                        ? { elided: true }
                        : {
                              elided: false,
                              label: page,
                              href: `?page=${page}`,
                              current: page === 4,
                          },
                ),
            }}
        />
    );
}
