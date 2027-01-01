import { useEffect, useRef, useState } from "react";
import type { AllianceProps, Ally } from "./types";
import { equipmentChoices, fighterName } from "./workflow";

export type Stage =
    "offer" | "manage" | "form" | `fighter-${number}` | "review" | "break";

export function stepsFor(ally: Ally, forming: boolean) {
    const steps: Array<{ step: Stage; label: string; fighterIndex?: number }> =
        [];
    if (forming) {
        steps.push({ step: "offer", label: "Choose alliance" });
        steps.push({ step: "form", label: "Alliance terms" });
    }
    if (ally.fighters.length) {
        ally.fighters.forEach((fighter, index) => {
            if (!equipmentChoices(fighter).length) return;
            steps.push({
                step: `fighter-${index + 1}`,
                label: fighterName(fighter, ally.fighters),
                fighterIndex: index,
            });
        });
        steps.push({ step: "review", label: "Review fighters" });
    }
    return steps;
}

export function address(href: string, ally: string, step: Stage) {
    const url = new URL(href, location.href);
    url.searchParams.set("ally", ally);
    url.searchParams.set("step", step);
    return url.pathname + url.search;
}

function stepAfterSkippedFighter(
    ally: Ally,
    steps: ReturnType<typeof stepsFor>,
    wanted: string | null,
) {
    const index = ally.fighters.findIndex(
        (_, i) => wanted === `fighter-${i + 1}`,
    );
    if (index < 0) return;
    return steps.find(
        (item) => item.step === "review" || (item.fighterIndex ?? -1) > index,
    )?.step;
}

function resolve(props: AllianceProps): {
    ally: Ally;
    step: Stage;
    redirect?: string;
} {
    const params = new URLSearchParams(location.search);
    const key = props.active?.ally || params.get("ally");
    const ally = props.allies.find((entry) => entry.key === key);
    const fallback: Stage = props.active ? "manage" : "offer";
    const wanted = params.get("step");
    if (!ally || !props.canEdit || props.mode === "closed")
        return { ally: ally ?? props.allies[0], step: fallback };
    if (wanted === "break" && props.active?.canBreak)
        return { ally, step: "break" as const };
    const steps =
        props.active && !props.active.canRecruit
            ? []
            : stepsFor(ally, !props.active);
    const match = steps.find((item) => item.step === wanted);
    if (match) return { ally, step: match.step };

    const step = stepAfterSkippedFighter(ally, steps, wanted);
    if (!step) return { ally, step: fallback };
    return { ally, step, redirect: address(props.href, ally.key, step) };
}

export function useRoute(
    props: AllianceProps,
    frozen: boolean,
    clearFeedback: () => void,
) {
    const [route, setRoute] = useState(() => resolve(props));
    const headingRef = useRef<HTMLHeadingElement>(null);
    const previous = useRef(route.step);
    const positions = useRef(new Map<number, { x: number; y: number }>());
    const nextEntry = useRef<number>(history.state?.allianceEntry ?? 0);
    const restoring = useRef<{ x: number; y: number } | null>(null);
    function rememberPosition() {
        positions.current.set(history.state?.allianceEntry ?? 0, {
            x: window.scrollX,
            y: window.scrollY,
        });
    }
    useEffect(() => {
        // Back and Forward leave the current step without calling visit().
        window.addEventListener("scroll", rememberPosition, { passive: true });
        return () => window.removeEventListener("scroll", rememberPosition);
    }, []);
    useEffect(() => {
        if (route.redirect)
            history.replaceState(history.state, "", route.redirect);
    }, [route]);
    useEffect(() => {
        const position = restoring.current;
        restoring.current = null;
        if (route.step !== previous.current) {
            previous.current = route.step;
            headingRef.current?.focus({ preventScroll: true });
            // The sticky site navigation sits above the workflow heading.
            if (position?.x || position?.y || window.scrollY || window.scrollX)
                window.scrollTo(position?.x ?? 0, position?.y ?? 0);
        }
    }, [route]);
    useEffect(() => {
        function restore() {
            if (frozen) {
                history.replaceState(
                    null,
                    "",
                    route.ally
                        ? address(props.href, route.ally.key, route.step)
                        : props.href,
                );
                return;
            }
            restoring.current = positions.current.get(
                history.state?.allianceEntry ?? 0,
            ) ?? { x: 0, y: 0 };
            clearFeedback();
            setRoute(resolve(props));
        }
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, [props, frozen, route, clearFeedback]);

    function visit(href: string, replace = false) {
        if (frozen) return;
        clearFeedback();
        if (replace) history.replaceState(history.state, "", href);
        else {
            rememberPosition();
            history.pushState({ allianceEntry: ++nextEntry.current }, "", href);
        }
        setRoute(resolve(props));
    }
    return {
        ...route,
        headingRef,
        visit,
        go: (step: Stage) => visit(address(props.href, route.ally.key, step)),
        select: (ally: Ally) =>
            visit(address(props.href, ally.key, "offer"), true),
    };
}
