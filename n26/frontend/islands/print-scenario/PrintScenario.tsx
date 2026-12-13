import type { CSSProperties } from "react";
import { Button, Icon, Link, SectionHeading, SplitRow } from "../../ui";

const PIPS: Record<string, string> = {
    "1": "000010000",
    "2": "001000100",
    "3": "001010100",
    "4": "101000101",
    "5": "101010101",
    "6": "101101101",
};

export type PrintScenarioProps = {
    page: string;
    orientation: string;
    margin: string;
    title: string;
    backHref: string;
    backLabel: string;
    results: {
        heading: string;
        label: string;
        face: string;
        parts: { text: string; bold: boolean }[];
        imageUrl: string;
        imageAlt: string;
    }[];
};

function Die({ value }: { value: string }) {
    const pips = PIPS[value] ?? "000000000";
    return (
        <span
            className="n26-print-die grid size-[1em] shrink-0 grid-cols-3 grid-rows-3 gap-[0.08em] rounded-[0.18em] border border-ink-300 bg-white p-[0.16em] shadow-sm dark:border-ink-600 dark:bg-ink-900"
            role="img"
            aria-label={
                value ? `A die showing ${value}` : "A die, not yet rolled"
            }
        >
            {[...pips].map((pip, index) => (
                <span
                    key={index}
                    className={
                        pip === "1"
                            ? "size-full rounded-full bg-ink-900 dark:bg-ink-100"
                            : "size-full rounded-full"
                    }
                />
            ))}
        </span>
    );
}

export function PrintScenario(props: PrintScenarioProps) {
    const orientation =
        props.orientation === "landscape" ? "landscape" : "portrait";
    return (
        <>
            <style>{`@page { size: ${props.page} ${orientation}; margin: ${props.margin}; }`}</style>
            <nav
                aria-label="Scenario print controls"
                className="border-b border-box-border bg-surface px-4 py-3 print:hidden"
            >
                <SplitRow>
                    <Link href={props.backHref}>{props.backLabel}</Link>
                    <Button
                        type="button"
                        data-busy="off"
                        onClick={() => window.print()}
                    >
                        <span className="flex items-center justify-center gap-2">
                            <Icon name="printer" />
                            Print
                        </span>
                    </Button>
                </SplitRow>
            </nav>
            <div
                className="n26-print-sheet n26-print-sheet-scroll"
                data-page={props.page}
                data-orientation={orientation}
                style={{ "--print-margin": props.margin } as CSSProperties}
            >
                <SectionHeading
                    level={1}
                    variant="prominent"
                    className="mb-3"
                >
                    {props.title}
                </SectionHeading>
                <div className="n26-print-scenario-list">
                    {props.results.map((result, index) => (
                        <div
                            className="n26-print-card"
                            key={`${index}-${result.heading}`}
                        >
                            <div className="n26-print-scenario-row">
                                <div className="n26-print-scenario-copy">
                                    <p className="n26-print-scenario-kicker">
                                        {result.heading}
                                    </p>
                                    <SectionHeading level={2} variant="section">
                                        {result.label}
                                    </SectionHeading>
                                </div>
                                <Die value={result.face} />
                            </div>
                            <p className="n26-print-scenario-body">
                                {result.parts.map((part, index) =>
                                    part.bold ? (
                                        <strong key={index}>{part.text}</strong>
                                    ) : (
                                        <span key={index}>{part.text}</span>
                                    ),
                                )}
                            </p>
                            {result.imageUrl ? (
                                <img
                                    src={result.imageUrl}
                                    alt={result.imageAlt}
                                    className="n26-print-scenario-figure"
                                />
                            ) : null}
                        </div>
                    ))}
                </div>
            </div>
        </>
    );
}
