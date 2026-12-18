import { mount as mountRoot } from "../../runtime/mount";
import { BaseRatingPage, type BaseRatingPageProps } from "./BaseRatingPage";

export function mount(element: HTMLElement, props: BaseRatingPageProps) {
    return mountRoot(element, BaseRatingPage, props);
}
