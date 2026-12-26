import { ColorName, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <Text variant="inherit">
                <ColorName
                    name="The Ashen Choir"
                    color="var(--color-violet-500)"
                />
            </Text>
            <Text variant="inherit">
                <ColorName
                    name="The Silent Ledger and the Long Count"
                    color=""
                />
            </Text>
            <Text variant="inherit">
                <ColorName name="Cog and Coil" color="" />
            </Text>
        </>
    );
}
