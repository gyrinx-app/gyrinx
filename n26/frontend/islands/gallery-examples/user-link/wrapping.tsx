import { Text, UserLink } from "../../../ui";

export default function Example() {
    return (
        <Text variant="small" className="max-w-56">
            <UserLink
                name="TheAshWasteArbitratorForDistrictTwentyTwoEast"
                href="#"
                wrap
            />{" "}
            recorded a battle.
        </Text>
    );
}
