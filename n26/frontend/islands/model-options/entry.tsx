import { mount as mountRoot } from "../../runtime/mount";
import type { ModelOptionsProps } from "./ModelOptions";
import { OptionsScreen } from "./OptionsScreen";
export function mount(element: HTMLElement, props: ModelOptionsProps) {
    return mountRoot(element, OptionsScreen, props);
}
