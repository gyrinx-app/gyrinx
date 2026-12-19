import { ButtonGroup, ButtonLink } from "../../../ui";

export default function Example() {
    return (
        <ButtonGroup>
            <ButtonLink size="sm" href="#">
                Edit
            </ButtonLink>
            <ButtonLink size="sm" href="#">
                Print
            </ButtonLink>
        </ButtonGroup>
    );
}
