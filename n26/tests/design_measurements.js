// Measure rendered values, including CSS variables resolved in this theme.
window.measureDesign = async () => {
    const root = document.documentElement;
    const style = getComputedStyle(root);
    const examples = [...document.querySelectorAll(".demo-canvas")];
    const scope = examples.length ? ".demo-canvas" : "main";
    const { violations, incomplete } = await axe.run(scope, {
        runOnly: {
            type: "tag",
            values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
        },
        resultTypes: ["violations", "incomplete"],
        elementRef: true,
    });
    const summarise = (results) =>
        results.flatMap(({ id, impact, nodes }) =>
            nodes.map(({ target, failureSummary, element }) => ({
                id,
                impact,
                target,
                label: (
                    element?.getAttribute("aria-label") ||
                    element?.textContent ||
                    ""
                )
                    .trim()
                    .slice(0, 60),
                failureSummary,
            })),
        );
    return {
        scheme: style.colorScheme,
        accent: style.getPropertyValue("--color-accent").trim(),
        background: getComputedStyle(document.body).backgroundColor,
        overflow: root.scrollWidth - root.clientWidth,
        violations: summarise(violations),
        incomplete: summarise(incomplete),
        examples: examples.map((example) => {
            const css = getComputedStyle(example);
            return {
                id: example.closest("section").id,
                gap: css.gap,
                padding: css.padding,
                overflow: example.scrollWidth - example.clientWidth,
                controls: [
                    ...example.querySelectorAll(
                        "button, a.rounded-button, input, select, textarea",
                    ),
                ]
                    .filter((el) => el.getClientRects().length)
                    .map((control) => {
                        const s = getComputedStyle(control);
                        return {
                            tag: control.localName,
                            height: s.height,
                            padding: s.padding,
                            font: [s.fontSize, s.fontWeight, s.lineHeight],
                            icon: control
                                .querySelector("svg")
                                ?.getBoundingClientRect().width,
                        };
                    }),
            };
        }),
    };
};
