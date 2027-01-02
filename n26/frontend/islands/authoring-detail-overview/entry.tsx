import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringDetailOverview,
    type AuthoringDetailOverviewProps,
} from "./AuthoringDetailOverview";

export function mount(
    element: HTMLElement,
    props: AuthoringDetailOverviewProps,
) {
    return mountRoot(element, AuthoringDetailOverview, props);
}
