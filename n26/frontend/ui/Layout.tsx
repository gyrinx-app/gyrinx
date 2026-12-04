import type { ComponentProps } from "react";

import cotton from "../generated/cotton.json";

type LayoutProps = Omit<ComponentProps<"div">, "className" | "style">;

export function Stack({
    spacing = "standard",
    ...props
}: LayoutProps & { spacing?: "standard" | "roomy" }) {
    return (
        <div
            {...props}
            className={
                cotton.layout[spacing === "roomy" ? "roomy-stack" : "stack"]
            }
        />
    );
}

export function InlineGroup(props: LayoutProps) {
    return <div {...props} className={cotton.layout.inline} />;
}
