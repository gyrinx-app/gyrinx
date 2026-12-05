import cotton from "../generated/cotton.json";
import { HelpPopover, Icon } from "./index";

export type FlowStep = {
    label: string;
    current?: boolean;
    complete?: boolean;
    skipped?: boolean;
    skip_reason?: string;
    href?: string;
};

/** The Cotton flow-progress pattern, with navigation owned by its workflow. */
export function FlowProgress({
    steps,
    label = "Progress",
    className = "",
    layout = "inline",
    onNavigate,
    disabled,
}: {
    steps: FlowStep[];
    label?: string;
    className?: string;
    layout?: "inline" | "sidebar";
    onNavigate?: (href: string) => void;
    disabled?: boolean;
}) {
    if (!steps.length) return null;
    const recipe = cotton.flowProgress;
    const short = steps.length <= 4;
    const sidebar = layout === "sidebar" ? recipe.sidebar : null;
    return (
        <nav
            aria-label={label}
            className={sidebar ? `${sidebar.root} ${className}` : className}
        >
            <ol
                role="list"
                className={
                    sidebar?.list ??
                    (short ? recipe.shortList : recipe.longList)
                }
            >
                {steps.map((step, index) => {
                    const state = step.current
                        ? "current"
                        : step.complete
                          ? "complete"
                          : step.skipped
                            ? "skipped"
                            : "future";
                    const style = recipe.states[state];
                    const href = step.href;
                    const next = steps[index + 1];
                    const stepLabel = (
                        <>
                            {step.label}
                            {sidebar && step.complete && (
                                <>
                                    {" "}
                                    <span className="sr-only">(completed)</span>
                                </>
                            )}
                        </>
                    );
                    return (
                        <li
                            key={index}
                            className={
                                sidebar
                                    ? step.current
                                        ? sidebar.currentItem
                                        : sidebar.item
                                    : short
                                      ? recipe.shortItem
                                      : recipe.longItem
                            }
                            aria-current={step.current ? "step" : undefined}
                        >
                            {sidebar ? (
                                <span
                                    className={sidebar.dots[state]}
                                    aria-hidden="true"
                                />
                            ) : (
                                <span className={style.circle}>
                                    {step.complete ? (
                                        <Icon
                                            name="check"
                                            className="size-4"
                                            label="Completed"
                                        />
                                    ) : (
                                        index + 1
                                    )}
                                </span>
                            )}
                            {sidebar && (step.current || index === 0) && (
                                <span
                                    aria-hidden="true"
                                    className={
                                        step.current
                                            ? sidebar.currentMarker
                                            : sidebar.pastMarker
                                    }
                                />
                            )}
                            {sidebar && steps[index - 1]?.current && (
                                <Icon
                                    name="arrow-right"
                                    className={sidebar.nextMarker}
                                />
                            )}
                            {step.skipped ? (
                                <HelpPopover
                                    label={`${step.label}: not required`}
                                    triggerContent={
                                        <span className={style.label}>
                                            {step.label}
                                        </span>
                                    }
                                >
                                    <p className="font-semibold">
                                        Not required
                                    </p>
                                    {step.skip_reason && (
                                        <p>{step.skip_reason}</p>
                                    )}
                                </HelpPopover>
                            ) : href ? (
                                <a
                                    href={href}
                                    className={style.link}
                                    aria-disabled={disabled}
                                    onClick={(event) => {
                                        if (disabled) {
                                            event.preventDefault();
                                        } else if (
                                            onNavigate &&
                                            !event.metaKey &&
                                            !event.ctrlKey &&
                                            !event.shiftKey &&
                                            !event.altKey
                                        ) {
                                            event.preventDefault();
                                            onNavigate(href);
                                        }
                                    }}
                                >
                                    {stepLabel}
                                </a>
                            ) : (
                                <span className={style.label}>{stepLabel}</span>
                            )}
                            {sidebar &&
                                next &&
                                !step.current &&
                                !next.current && (
                                    <Icon
                                        name="chevron-right"
                                        className={sidebar.connector}
                                    />
                                )}
                            {!sidebar && short && next && (
                                <span
                                    aria-hidden="true"
                                    className={recipe.separator}
                                />
                            )}
                        </li>
                    );
                })}
            </ol>
        </nav>
    );
}
