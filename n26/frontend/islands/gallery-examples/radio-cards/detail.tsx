import { useId, useState } from "react";
import { RadioCard, RadioCards } from "../../../ui";

export default function Example() {
    const name = useId();
    const [type, setType] = useState("territory");
    return (
        <RadioCards legend="Campaign type" min="24rem">
            <RadioCard
                name={name}
                value="territory"
                label="Territory campaign"
                description="The core rulebook's campaign: gangs fight for control of Territory."
                details={
                    <>
                        Every gang has its own Settlement.
                        <br />
                        Territories change hands.
                        <br />
                        Every gang starts with Reputation at 0 and one
                        Settlement.
                    </>
                }
                checked={type === "territory"}
                onChange={() => setType("territory")}
            />
            <RadioCard
                name={name}
                value="dominion"
                label="Dominion"
                description="A longer campaign, with more Territory to fight over."
                details="Every gang starts with two Territories."
                checked={type === "dominion"}
                onChange={() => setType("dominion")}
            />
        </RadioCards>
    );
}
