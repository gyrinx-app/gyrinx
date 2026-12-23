import { mount as mountRoot } from "../../runtime/mount";
import { Feedback, type FeedbackProps } from "./Feedback";
export function mount(element: HTMLElement, props: FeedbackProps) {
    return mountRoot(element, Feedback, props);
}
