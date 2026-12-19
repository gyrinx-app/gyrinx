import { Button } from "../../../ui";

export default function Example() {
    return (
        <>
            <Button outlined>Default</Button>
            <Button variant="primary" outlined>
                Primary
            </Button>
            <Button variant="success" outlined>
                Success
            </Button>
            <Button variant="danger" outlined>
                Danger
            </Button>
            <Button variant="ghost" outlined>
                Ghost
            </Button>
        </>
    );
}
