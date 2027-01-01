import { mount as mountRoot } from "../../runtime/mount";
import { AuthoringForm, type AuthoringFormProps } from "./AuthoringForm";

export function mount(element: HTMLElement, props: AuthoringFormProps) {
    return mountRoot(element, AuthoringForm, props);
}
