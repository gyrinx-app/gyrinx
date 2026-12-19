import { Button, InlineGroup, Input } from "../../../ui";

export default function Example() {
    return (
        <form onSubmit={(event) => event.preventDefault()}>
            <InlineGroup variant="roomy">
                <Input name="q" aria-label="Search" placeholder="Search…" />
                <Button type="submit" variant="primary">
                    Submit
                </Button>
            </InlineGroup>
        </form>
    );
}
