import { mount as mountRoot } from "../../runtime/mount";
import { HomeSignup, type HomeSignupProps } from "./HomeSignup";

export function mount(element: HTMLElement, props: HomeSignupProps) {
    return mountRoot(element, HomeSignup, props);
}
