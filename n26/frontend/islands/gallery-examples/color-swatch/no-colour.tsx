import { ColorSwatch, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <Text variant="inherit">
                <ColorSwatch color="var(--color-violet-500)" /> The Ashen Choir
            </Text>
            <Text variant="inherit">
                <ColorSwatch color="" /> The Silent Ledger and the Long Count
            </Text>
            <Text variant="inherit">
                <ColorSwatch color="" /> Cog and Coil
            </Text>
        </>
    );
}
