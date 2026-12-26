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
                    name="Rust in Peace"
                    color="var(--color-amber-500)"
                />
            </Text>
            <Text variant="inherit">
                <ColorName
                    name="Sump City Rats"
                    color="var(--color-teal-500)"
                />
            </Text>
            <Text variant="inherit">
                <ColorName
                    name="A literal, frozen because someone chose it"
                    color="#8d9900"
                />
            </Text>
            <Text variant="inherit">
                <ColorName
                    name="The theme's own accent, which follows it"
                    color="var(--color-accent)"
                />
            </Text>
        </>
    );
}
