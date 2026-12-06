import type { ComponentProps } from "react";
import { mount as mountRoot } from "../../runtime/mount";
import { ModelPicture, ModelStatusLink } from "../../ui/ModelCard";

type Props =
    | { kind: "picture"; href: string }
    | ({ kind: "status" } & ComponentProps<typeof ModelStatusLink>);

function ModelCardControl(props: Props) {
    if (props.kind === "picture") return <ModelPicture href={props.href} />;
    return <ModelStatusLink {...props} />;
}

export function mount(element: HTMLElement, props: Props) {
    return mountRoot(element, ModelCardControl, props);
}
