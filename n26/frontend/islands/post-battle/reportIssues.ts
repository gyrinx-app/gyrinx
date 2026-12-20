import type { ReportDisplay } from "./types";

/** A response describes the submitted entries. Keep errors for untouched
 * fields while the next preview is pending, including edits made in flight.
 */
export function reportIssues(display: ReportDisplay, draft: URLSearchParams) {
    const messages = new Map<string, string[]>();
    const counts = new Map<string, number>();
    function register(
        name: string,
        submitted: string,
        errors: string[],
        prefix = "",
    ) {
        const unchanged = (draft.get(name) ?? "") === submitted;
        if (unchanged && errors.length) messages.set(name, errors);
        for (const error of errors) {
            const label = prefix + error;
            counts.set(label, (counts.get(label) ?? 0) + Number(unchanged));
        }
    }

    if (display.showErrors && display.errors.length) {
        if (display.participationError)
            register("participation_confirmed", "", [
                display.participationError,
            ]);
        for (const line of display.mission.creditLines) {
            register(
                `credit-${line.id}-amount`,
                line.amount,
                line.amountErrors,
            );
            register(
                `credit-${line.id}-reason`,
                line.reason,
                line.reasonErrors,
            );
        }
        for (const model of display.models) {
            for (const key of ["xp", "status", "equipment", "note"] as const) {
                const errors = model.fieldErrors[key];
                if (errors)
                    register(
                        `${model.prefix}-${key}`,
                        model[key],
                        errors,
                        `${model.name}: `,
                    );
            }
        }
    }
    const summary = display.errors.filter((error) => counts.get(error) !== 0);
    // Two rows can share the same message in the summary.
    const count = summary.reduce((n, error) => n + (counts.get(error) ?? 1), 0);
    return { summary, count, messages };
}
