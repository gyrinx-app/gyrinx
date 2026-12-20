import { mount as mountRoot } from "../../runtime/mount";
import { ReportScreens } from "./ReportScreens";
import type { ReportPage } from "./readReport";

export function mount(element: HTMLElement, props: ReportPage) {
    return mountRoot(element, ReportScreens, props);
}
