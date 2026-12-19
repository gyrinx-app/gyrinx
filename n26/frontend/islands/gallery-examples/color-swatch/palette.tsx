import { ColorSwatch, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <Text variant="inherit">
                <ColorSwatch color="var(--color-violet-500)" /> The Ashen Choir
            </Text>
            <Text variant="inherit">
                <ColorSwatch color="var(--color-amber-500)" /> Rust in Peace
            </Text>
            <Text variant="inherit">
                <ColorSwatch color="var(--color-teal-500)" /> Sump City Rats
            </Text>
            <Text variant="inherit">
                <ColorSwatch color="#8d9900" /> A literal, frozen because
                someone chose it
            </Text>
            <Text variant="inherit">
                <ColorSwatch color="var(--color-accent)" /> The theme's own
                accent, which follows it
            </Text>
        </>
    );
}
