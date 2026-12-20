import { mount as mountRoot } from "../../runtime/mount";
import {
    ChoiceWorkflow,
    type ChoiceWorkflowProps,
} from "../../choices/ChoiceWorkflow";
import { ChoiceScreens } from "../../choices/ChoiceScreens";

export function mount(element: HTMLElement, props: ChoiceWorkflowProps) {
    return mountRoot(
        element,
        props.dialog ? ChoiceWorkflow : ChoiceScreens,
        props,
    );
}
