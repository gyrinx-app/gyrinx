import { Fragment } from "react";
import {
    Button,
    InlineGroup,
    SectionHeading,
    type ButtonLinkVariant,
} from "../../../ui";

const labels: Record<ButtonLinkVariant, string> = {
    default: "Default",
    primary: "Primary",
    success: "Success",
    subtle: "Subtle",
    danger: "Danger",
    ghost: "Ghost",
    tint: "Tint",
    text: "Text",
    "text-danger": "Text-danger",
};

export default function Example() {
    const variants = Object.keys(labels) as ButtonLinkVariant[];
    return (
        <div className="grid grid-cols-2 items-center gap-3">
            <SectionHeading level={4} variant="compact">
                Enabled
            </SectionHeading>
            <SectionHeading level={4} variant="compact">
                Disabled
            </SectionHeading>
            {variants.map((variant) => {
                const label = labels[variant];
                return (
                    <Fragment key={variant}>
                        <InlineGroup>
                            <Button variant={variant}>{label}</Button>
                            <Button variant={variant} outlined>
                                {label}
                            </Button>
                        </InlineGroup>
                        <InlineGroup>
                            <Button variant={variant} disabled>
                                {label}
                            </Button>
                            <Button variant={variant} outlined disabled>
                                {label}
                            </Button>
                        </InlineGroup>
                    </Fragment>
                );
            })}
        </div>
    );
}
