import { useState } from "react";
import { BulkSelection, CheckboxCard, Stack } from "../../../ui";

const assets = ["Old Ruins", "Workshop", "Water Tower"];

export default function Example() {
    const [selected, setSelected] = useState(["Workshop"]);

    return (
        <Stack as="fieldset" aria-label="Campaign assets">
            <BulkSelection
                label="Select all assets"
                selected={selected.length}
                total={assets.length}
                onAll={() => setSelected(assets)}
                onNone={() => setSelected([])}
            />
            <Stack spacing="compact">
                {assets.map((asset) => (
                    <CheckboxCard
                        key={asset}
                        label={asset}
                        checked={selected.includes(asset)}
                        onCheckedChange={(checked) =>
                            setSelected(
                                checked
                                    ? [...selected, asset]
                                    : selected.filter((name) => name !== asset),
                            )
                        }
                    />
                ))}
            </Stack>
        </Stack>
    );
}
