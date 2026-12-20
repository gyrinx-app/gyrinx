import { mount as mountRoot } from "../../runtime/mount";
import { ChoiceWorkflow, type ChoiceWorkflowProps } from "./ChoiceWorkflow";
import { ChoiceScreens } from "./ChoiceScreens";

export function mount(element: HTMLElement, props: ChoiceWorkflowProps) {
    return mountRoot(
        element,
        props.dialog ? ChoiceWorkflow : ChoiceScreens,
        props,
    );
}
