import { mount as mountRoot } from "../../runtime/mount";
import { ActionBuilder, type ActionBuilderProps } from "./ActionBuilder";
import { GangActionFields, type GangActionProps } from "./GangActionFields";

import {
    ImprovementEditor,
    type ImprovementEditorProps,
} from "./ImprovementEditor";

export function mount(
    element: HTMLElement,
    props: ActionBuilderProps | ImprovementEditorProps | GangActionProps,
) {
    if ("subject" in props) return mountRoot(element, GangActionFields, props);
    if ("catalogue" in props)
        return mountRoot(element, ImprovementEditor, props);
    return mountRoot(element, ActionBuilder, props);
}
