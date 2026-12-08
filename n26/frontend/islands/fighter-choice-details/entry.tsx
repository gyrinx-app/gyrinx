import { useState } from "react";
import { mount as mountRoot } from "../../runtime/mount";
import { Alert, Button, Stack } from "../../ui";
import {
    FighterChoiceDetailsEditor,
    type CounterOption,
} from "../../ui/FighterChoiceDetailsEditor";

type Props = { values: string[]; counters: CounterOption[]; error?: string };
function SavedDetails(props: Props) {
    const [values, setValues] = useState(props.values);
    return (
        <Stack>
            {props.error && <Alert tone="error">{props.error}</Alert>}
            <FighterChoiceDetailsEditor
                headingLevel={2}
                values={values}
                counters={props.counters}
                shared
                onChange={setValues}
            />
            <input
                type="hidden"
                name="details"
                value={JSON.stringify(values)}
            />
            <div>
                <Button
                    type="submit"
                    variant="success"
                    disabled={values.includes("")}
                >
                    Save fighter details
                </Button>
            </div>
        </Stack>
    );
}
export function mount(element: HTMLElement, props: Props) {
    return mountRoot(element, SavedDetails, props);
}
