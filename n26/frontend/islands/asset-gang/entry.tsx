import { mount as mountRoot } from "../../runtime/mount";
import { AssetGang, type AssetGangProps } from "./AssetGang";

export function mount(element: HTMLElement, props: AssetGangProps) {
    return mountRoot(element, AssetGang, props);
}
