/*
 * Reveal extra Latest updates on the home page while they fit beside the
 * gang list. The server already hides entries past the compact preview, so
 * stacked layouts and pages without this script keep that shorter list.
 */
(function () {
    "use strict";

    var DESKTOP = window.matchMedia("(min-width: 64rem)");

    function previewCount(root) {
        var preview = parseInt(root.dataset.homeChangelogPreview, 10);
        return isNaN(preview) ? 5 : preview;
    }

    function fit() {
        var root = document.querySelector("[data-home-changelog]");
        var gangs = document.querySelector("[data-home-gangs]");
        if (!root || !gangs) return;

        var items = root.querySelectorAll("[data-home-changelog-entry]");
        var preview = previewCount(root);
        var i;

        for (i = 0; i < items.length; i++) {
            items[i].hidden = i >= preview;
        }
        if (!DESKTOP.matches) return;

        var budget = gangs.getBoundingClientRect().height;
        for (i = preview; i < items.length; i++) {
            items[i].hidden = false;
            if (root.getBoundingClientRect().height > budget + 1) {
                items[i].hidden = true;
                break;
            }
        }
    }

    function watch() {
        var gangs = document.querySelector("[data-home-gangs]");
        fit();
        if (!gangs || typeof ResizeObserver === "undefined") return;
        new ResizeObserver(fit).observe(gangs);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", watch);
    } else {
        watch();
    }
    DESKTOP.addEventListener("change", fit);
    window.addEventListener("load", fit);
})();
