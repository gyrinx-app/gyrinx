import { useId, useState } from "react";
import { Badge, RadioCard, RadioCards } from "../../../ui";

export default function Example() {
    const name = useId();
    const [scope, setScope] = useState("gang-and-models");
    return (
        <RadioCards legend="Who it reaches" min="15rem">
            <RadioCard
                name={name}
                value="gang-and-models"
                label="The gang carrying it and all models"
                description="Affects the gang and all models, in a different way per effect. Use with care."
                flair={<Badge>Deprecated</Badge>}
                checked={scope === "gang-and-models"}
                onChange={() => setScope("gang-and-models")}
            />
            <RadioCard
                name={name}
                value="gang"
                label="The gang carrying it"
                description="Applied only to the gang; does not reach the models."
                checked={scope === "gang"}
                onChange={() => setScope("gang")}
            />
        </RadioCards>
    );
}
