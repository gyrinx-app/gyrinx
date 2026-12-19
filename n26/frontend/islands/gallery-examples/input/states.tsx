import { Input } from "../../../ui";

export default function Example() {
    return (
        <>
            <Input
                aria-label="Disabled input"
                defaultValue="Can't touch this"
                disabled
            />
            <Input
                aria-label="Read-only input"
                defaultValue="Look but don't type"
                readOnly
            />
        </>
    );
}
