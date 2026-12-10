import { mount as mountRoot } from "../../runtime/mount";
import { ActionBuilder, type ActionBuilderProps } from "./ActionBuilder";

import {
    ImprovementEditor,
    type ImprovementEditorProps,
} from "./ImprovementEditor";

export function mount(
    element: HTMLElement,
    props: ActionBuilderProps | ImprovementEditorProps,
) {
    if ("catalogue" in props)
        return mountRoot(element, ImprovementEditor, props);
    return mountRoot(element, ActionBuilder, props);
}
