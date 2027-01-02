import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringIngestSheet,
    type AuthoringIngestSheetProps,
} from "./AuthoringIngestSheet";

export function mount(element: HTMLElement, props: AuthoringIngestSheetProps) {
    return mountRoot(element, AuthoringIngestSheet, props);
}
