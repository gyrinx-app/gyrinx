import { Button, ButtonLink, InlineGroup } from "../../../ui";

export default function Example() {
    return (
        <>
            <form method="get" action="">
                <InlineGroup variant="roomy">
                    <Button type="submit" variant="primary">
                        Submit this form
                    </Button>
                    <ButtonLink href="?">Follow this link</ButtonLink>
                    <Button type="submit" variant="subtle" data-busy="off">
                        Submit, never busy
                    </Button>
                </InlineGroup>
            </form>
            <InlineGroup variant="roomy">
                <Button variant="primary" busy>
                    Working
                </Button>
                <Button busy>Working</Button>
                <Button variant="danger" size="xs" busy>
                    Working
                </Button>
                <Button variant="success" size="lg" busy>
                    Working
                </Button>
            </InlineGroup>
        </>
    );
}
