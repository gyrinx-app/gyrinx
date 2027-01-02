import { mount as mountRoot } from "../../runtime/mount";
import { WeaponProfile, type WeaponProfileProps } from "./WeaponProfile";

export function mount(element: HTMLElement, props: WeaponProfileProps) {
    return mountRoot(element, WeaponProfile, props);
}
