import { Button, ButtonGroup, Icon } from "../../../ui";

export default function Example() {
    return (
        <>
            <ButtonGroup aria-label="Move selection">
                <Button size="sm" compact aria-label="Move up" disabled>
                    <span className="n26-icon-only">
                        <Icon name="arrow-up" />
                    </span>
                </Button>
                <Button size="sm" compact aria-label="Move down">
                    <span className="n26-icon-only">
                        <Icon name="arrow-down" />
                    </span>
                </Button>
            </ButtonGroup>
            <Button size="sm" compact disabled>
                Group
            </Button>
        </>
    );
}
