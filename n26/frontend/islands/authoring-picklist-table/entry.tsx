import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringPicklistTable,
    type AuthoringPicklistTableProps,
} from "./AuthoringPicklistTable";

export function mount(
    element: HTMLElement,
    props: AuthoringPicklistTableProps,
) {
    return mountRoot(element, AuthoringPicklistTable, props);
}
