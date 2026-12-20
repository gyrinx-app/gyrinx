// Keep the campaign's layout until React has filled the gang table. Back can
// restore the scroll offset while the server-rendered table host is still empty.
(() => {
    const selector = '[data-react-name="campaign-gangs"]';
    // Each disclosure owns a stable host. The post-cycle table also renders
    // without a disclosure when only a single gang needs attention.
    const details = () =>
        document.getElementById("n26-campaign-figures")?.closest("details");
    const postCycle = () =>
        document.getElementById("post-cycle")?.closest("details");
    const navigation = performance.getEntriesByType("navigation")[0]?.type;
    const saved =
        navigation === "back_forward" ? history.state?.campaignLayout : null;
    if (saved) {
        // Some browsers close native disclosures on Back.
        document.addEventListener(
            "readystatechange",
            () => {
                const info = details();
                const sequence = postCycle();
                if (info && typeof saved.detailsOpen === "boolean")
                    info.open = saved.detailsOpen;
                if (sequence && typeof saved.postCycleOpen === "boolean")
                    sequence.open = saved.postCycleOpen;
            },
            { once: true },
        );
    }

    if (
        saved?.width === window.innerWidth &&
        Number.isFinite(saved.height) &&
        saved.height > 0
    ) {
        const style = document.documentElement.style;
        const property = "--campaign-gangs-height";
        style.setProperty(property, `${saved.height}px`);
        document.addEventListener("DOMContentLoaded", () => {
            const host = document.querySelector(selector);
            const observer = new MutationObserver(release);
            function release() {
                style.removeProperty(property);
                observer.disconnect();
                window.removeEventListener("resize", release);
            }
            if (!host || host.querySelector("table")) {
                release();
                return;
            }
            observer.observe(host, { childList: true });
            window.addEventListener("resize", release);
        });
    }

    // At pagehide the browser can already have taken its history snapshot.
    window.addEventListener("click", (event) => {
        if (
            event.defaultPrevented ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey ||
            !(event.target instanceof Element) ||
            !event.target.closest("#campaign-sections a[href]")
        )
            return;
        const host = document.querySelector(selector);
        const detailsOpen = details()?.open;
        const postCycleOpen = postCycle()?.open;
        const height = host?.querySelector("table")
            ? host.getBoundingClientRect().height
            : 0;
        if (
            !detailsOpen &&
            postCycleOpen === undefined &&
            !height &&
            !history.state?.campaignLayout
        )
            return;
        // Once the reader leaves from a section below the post-cycle handoff,
        // its fragment would send WebKit back to the table and reopen it.
        const staleFragment = location.hash === "#post-cycle";
        history.replaceState(
            {
                ...history.state,
                campaignLayout: {
                    detailsOpen,
                    postCycleOpen,
                    width: window.innerWidth,
                    height,
                },
            },
            "",
            staleFragment ? location.pathname + location.search : location.href,
        );
    });

    // WebKit can apply the same scroll adjustment twice when tables above
    // a deep link load. Give it the original fragment once those tables
    // replace their fallbacks, unless the reader has already taken control.
    const hash = location.hash;
    if (
        navigation !== "navigate" ||
        !/^#(battles|assets|log|players)$/.test(hash)
    )
        return;
    const controller = new AbortController();
    const { signal } = controller;
    const stop = () => controller.abort();
    for (const event of [
        "wheel",
        "pointerdown",
        "keydown",
        "touchstart",
        "hashchange",
        "pagehide",
    ]) {
        window.addEventListener(event, stop, { passive: true, signal });
    }

    function align() {
        if (signal.aborted) return;
        stop();
        const target = document.querySelector(hash);
        if (!target || location.hash !== hash) return;
        const margin = parseFloat(getComputedStyle(target).scrollMarginTop);
        if (Math.abs(target.getBoundingClientRect().top - margin) > 1) {
            target.scrollIntoView({ block: "start", behavior: "instant" });
        }
    }

    document.addEventListener(
        "readystatechange",
        () => {
            const pending = new Set(
                document.querySelectorAll(
                    '#campaign-sections :is([data-react-name="campaign-gangs"], [data-react-name="campaign-assets"], [data-react-name="campaign-log"])',
                ),
            );
            const observer = new MutationObserver((mutations) => {
                for (const mutation of mutations)
                    pending.delete(mutation.target);
                if (pending.size) return;
                observer.disconnect();
                // Let native anchoring settle before checking the final location.
                requestAnimationFrame(() => requestAnimationFrame(align));
            });
            for (const host of pending)
                observer.observe(host, { childList: true });
            signal.addEventListener("abort", () => observer.disconnect(), {
                once: true,
            });
        },
        { once: true, signal },
    );
})();
