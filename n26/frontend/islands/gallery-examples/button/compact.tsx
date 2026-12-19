import { ButtonLink, InlineGroup, Stack } from "../../../ui";

export default function Example() {
    return (
        <Stack spacing="roomy">
            <div className="flex items-center">
                <ButtonLink size="xs" variant="ghost" compact href="#">
                    Equip
                </ButtonLink>
                <ButtonLink size="xs" variant="ghost" compact href="#">
                    Edit
                </ButtonLink>
            </div>
            <InlineGroup>
                <ButtonLink size="xs" variant="ghost" href="#">
                    Equip
                </ButtonLink>
                <ButtonLink size="xs" variant="ghost" href="#">
                    Edit
                </ButtonLink>
            </InlineGroup>
        </Stack>
    );
}
