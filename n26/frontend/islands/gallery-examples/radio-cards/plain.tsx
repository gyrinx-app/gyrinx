import { useId, useState } from "react";
import { RadioCard, RadioCards } from "../../../ui";

export default function Example() {
    const name = useId();
    const [purpose, setPurpose] = useState("campaign");
    return (
        <RadioCards legend="What this list is for" min="20rem">
            <RadioCard
                name={name}
                value="campaign"
                label="A campaign gang"
                description="Spends credits, keeps a ledger, carries its wounds between games."
                checked={purpose === "campaign"}
                onChange={() => setPurpose("campaign")}
            />
            <RadioCard
                name={name}
                value="oneoff"
                label="A one-off list"
                description="Built to a budget for a single game and then forgotten."
                checked={purpose === "oneoff"}
                onChange={() => setPurpose("oneoff")}
            />
        </RadioCards>
    );
}
