import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringIngestPreview,
    type AuthoringIngestPreviewProps,
} from "./AuthoringIngestPreview";

export function mount(
    element: HTMLElement,
    props: AuthoringIngestPreviewProps,
) {
    return mountRoot(element, AuthoringIngestPreview, props);
}
