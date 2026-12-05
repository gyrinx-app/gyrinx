import { mount as mountRoot } from "../../runtime/mount";
import { CreateGang, type CreateGangProps } from "./CreateGang";

export function mount(element: HTMLElement, props: CreateGangProps) {
    return mountRoot(element, CreateGang, props);
}
