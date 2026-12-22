const printRecord = document.getElementById("print");
if (printRecord) {
    printRecord.hidden = false;
    printRecord.addEventListener("click", () => window.print());
}

const pages = Array.from(document.querySelectorAll("main > section"));
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
let timer;

function animateSignal(page) {
    if (reduced.matches) return;
    const waves = [
        "M66 163 L133 95 L200 171 L266 75 L333 200",
        "M66 237 L133 305 L200 229 L266 325 L333 200",
    ];
    page.querySelectorAll(".vox path").forEach((path, i) => {
        path.animate(
            [
                {
                    d: 'path("M66 200 L133 200 L200 200 L266 200 L333 200")',
                    strokeWidth: 12,
                },
                { d: 'path("' + waves[i] + '")', strokeWidth: 22 },
                {
                    d: 'path("' + path.getAttribute("d") + '")',
                    strokeWidth: 70,
                },
            ],
            { duration: 1100, easing: "ease-in-out" },
        );
    });
}

function openPage() {
    clearTimeout(timer);
    const current =
        pages.find((page) => page.id === location.hash.slice(1)) || pages[0];
    for (const page of pages) page.hidden = page !== current;
    const button = current.querySelector(".reveal");
    if (button) {
        const reveal = () => {
            current.classList.remove("receiving");
            if (document.activeElement === button)
                current.querySelector("a.next").focus({ preventScroll: true });
            button.hidden = true;
        };
        current.classList.add("receiving");
        button.hidden = false;
        button.onclick = reveal;
        const words = current
            .querySelector(".intro")
            .textContent.trim()
            .split(/\s+/).length;
        timer = setTimeout(reveal, Math.max(4200, words * 290));
    }
    const heading = current.querySelector("h1,h2");
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    animateSignal(current);
}
document.body.classList.add("enhanced");
window.addEventListener("hashchange", openPage);
openPage();
