import { mount as mountRoot } from "../../runtime/mount";
import { Alliances } from "./Alliances";
import { Permission, type PermissionProps } from "./Permission";
import type { AllianceProps } from "./types";

export function mount(
    element: HTMLElement,
    props: AllianceProps | PermissionProps,
) {
    if (props.mode === "permission")
        return mountRoot(element, Permission, props);
    return mountRoot(element, Alliances, props);
}
