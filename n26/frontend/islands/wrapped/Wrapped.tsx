import { useEffect, useRef, useState } from "react";
import { Button, SectionHeading, LiveRegion } from "../../ui";

type Transmission = { speaker: string; intro: string; message: string };
type Chapter = {
    id: string;
    art: string;
    edition: string;
    image: string;
    title: string;
    question: string;
    recordNote: string;
    headline: string;
    detail: string;
    entries: [string, string][];
    transmission: Transmission;
};
type Comparison = {
    edition: string;
    first: string;
    house: string;
    weapon: string;
    gangs: number;
    battles: number;
};
export type WrappedProps = {
    year: number;
    other: number;
    alternate: string;
    home: string;
    create: string;
    player: string;
    edition: string;
    reputation: string;
    reason: string;
    totals: [string, number][];
    cover: string;
    cat: string;
    opening: Transmission;
    closing: Transmission;
    comparison: Comparison[];
    chapters: Chapter[];
};

function Signal() {
    const ref = useRef<SVGSVGElement>(null);
    useEffect(() => {
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches)
            return;
        const waves = [
            "M66 163 L133 95 L200 171 L266 75 L333 200",
            "M66 237 L133 305 L200 229 L266 325 L333 200",
        ];
        ref.current?.querySelectorAll("path").forEach((path, i) =>
            path.animate?.(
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
            ),
        );
    }, []);
    return (
        <svg
            ref={ref}
            aria-hidden="true"
            viewBox="31 91 337 219"
            fill="none"
            stroke="currentColor"
            strokeWidth="70"
            strokeLinecap="round"
            strokeLinejoin="round"
        >
            <path d="M66 162 L133 153 L200 144 L266 135 L333 126" />
            <path d="M66 275 L133 266 L200 257 L266 248 L333 239" />
        </svg>
    );
}

function ComparisonTable({ rows }: { rows: Comparison[] }) {
    const fields = [
        ["first", "First gang"],
        ["house", "Favourite House"],
        ["weapon", "Favourite weapon"],
        ["gangs", "Gang records"],
        ["battles", "Battles"],
    ] as const;
    return (
        <table>
            <thead>
                <tr>
                    <th scope="col">Record</th>
                    {rows.map((r) => (
                        <th key={r.edition} scope="col">
                            {r.edition}
                        </th>
                    ))}
                </tr>
            </thead>
            <tbody>
                {fields
                    .filter(([key]) => rows.some((r) => r[key] !== ""))
                    .map(([key, label]) => (
                        <tr key={key}>
                            <th scope="row">{label}</th>
                            {rows.map((r) => (
                                <td key={r.edition}>
                                    {r[key] === "" ? "—" : r[key]}
                                </td>
                            ))}
                        </tr>
                    ))}
            </tbody>
        </table>
    );
}

function Page({ file, index }: { file: WrappedProps; index: number }) {
    const { chapters, year, player } = file;
    const chapter = chapters[index];
    const closing = index === chapters.length;
    const emptyArchive = !file.edition && year < file.other;
    const message =
        chapter?.transmission ?? (closing ? file.closing : file.opening);
    const [waiting, setWaiting] = useState(Boolean(message.intro));
    const sheet = useRef<HTMLElement>(null);
    useEffect(() => {
        sheet.current?.focus({ preventScroll: true });
        window.scrollTo(0, 0);
    }, []);
    // Allow time to take in the illustration, then read at about 176 words per minute.
    const words = message.intro.trim().split(/\s+/).length;
    const delay = Math.max(6800, 1020 + words * 340);
    useEffect(() => {
        if (!waiting) return;
        const timer = window.setTimeout(() => setWaiting(false), delay);
        return () => window.clearTimeout(timer);
    }, [delay, waiting]);
    const previous = chapters[index - 1]?.id ?? "contents";
    const next = chapters[index + 1];
    const badge = chapter?.edition || file.edition;
    const title =
        chapter?.title ??
        (closing ? "Your record" : "Your year in the Underhive");
    return (
        <section
            ref={sheet}
            tabIndex={-1}
            aria-label={title}
            id={chapter?.id ?? (closing ? "record" : "contents")}
            className={[
                chapter ? "chapter" : closing ? "record" : "contents",
                chapter?.art,
                waiting ? "receiving" : "",
            ].join(" ")}
        >
            <div className="plate">
                <img
                    src={chapter?.image ?? (closing ? file.cat : file.cover)}
                    alt=""
                />
                <a className="exit" href={file.home}>
                    ← Home
                </a>
                <div className="vox">
                    {waiting && (
                        <span
                            aria-hidden="true"
                            className="reception"
                            style={{ animationDuration: delay + "ms" }}
                        />
                    )}
                    <Signal />
                    <b>
                        ++ Gyrinx transmission ++
                        <br />
                        {message.speaker} / {year}
                    </b>
                    <LiveRegion className="message">
                        <p>++ {waiting ? message.intro : message.message}</p>
                    </LiveRegion>
                </div>
            </div>
            <div className="paper">
                <header>
                    {index < 0 ? (
                        <strong>Gyrinx Wrapped</strong>
                    ) : (
                        <a href="#contents">↑ Contents</a>
                    )}
                    <span>
                        {badge && badge + " / "}
                        {chapter
                            ? String(index + 1).padStart(2, "0") +
                              " of " +
                              chapters.length
                            : year}
                    </span>
                </header>
                <LiveRegion className="copy">
                    {chapter ? (
                        <>
                            <SectionHeading level={2}>{title}</SectionHeading>
                            <p className="question">{chapter.question}</p>
                            {!waiting && (
                                <div className="result">
                                    <SectionHeading level={3}>
                                        {chapter.headline}
                                    </SectionHeading>
                                    <p>{chapter.detail}</p>
                                    {chapter.art === "bridge" && (
                                        <ComparisonTable
                                            rows={file.comparison}
                                        />
                                    )}
                                    {chapter.entries.length > 0 && (
                                        <dl>
                                            {chapter.entries.map(
                                                ([label, value], i) => (
                                                    <div key={i}>
                                                        <dt>{label}</dt>
                                                        <dd>{value}</dd>
                                                    </div>
                                                ),
                                            )}
                                        </dl>
                                    )}
                                </div>
                            )}
                        </>
                    ) : closing ? (
                        <>
                            <SectionHeading level={2}>
                                Your record
                            </SectionHeading>
                            <SectionHeading level={3}>
                                {file.reputation || player}
                            </SectionHeading>
                            <p className="subject">
                                {file.reputation && player + " · "}
                                {year}
                            </p>
                            {file.reason && (
                                <p className="reason">{file.reason}</p>
                            )}
                            <dl>
                                {!chapters.length &&
                                    file.totals.map(([label, value]) => (
                                        <div key={label}>
                                            <dt>{label}</dt>
                                            <dd>{value}</dd>
                                        </div>
                                    ))}
                                {chapters.map((c) => (
                                    <div key={c.id}>
                                        <dt>
                                            {c.title} {c.edition}
                                        </dt>
                                        <dd>
                                            {c.art === "memorial"
                                                ? c.detail
                                                : c.headline}
                                            {c.recordNote && (
                                                <span className="record-note">
                                                    {c.recordNote}
                                                </span>
                                            )}
                                        </dd>
                                    </div>
                                ))}
                            </dl>
                            <p className="note">
                                From your retained records.{" "}
                                <span>
                                    The printout includes the names above.
                                </span>
                            </p>
                        </>
                    ) : (
                        <>
                            <SectionHeading level={1}>
                                Your year
                                <br />
                                in the <em>Underhive</em>
                            </SectionHeading>
                            {file.edition ? (
                                <>
                                    <p className="subject">
                                        Prepared for <strong>{player}</strong>
                                    </p>
                                    <dl className="totals">
                                        {file.totals.map(([label, value]) => (
                                            <div key={label}>
                                                <dt>{label}</dt>
                                                <dd>{value}</dd>
                                            </div>
                                        ))}
                                    </dl>
                                    <nav aria-label="Contents">
                                        <SectionHeading level={2}>
                                            Contents
                                        </SectionHeading>
                                        {chapters.map((c, i) => (
                                            <a key={c.id} href={"#" + c.id}>
                                                <small>
                                                    {String(i + 1).padStart(
                                                        2,
                                                        "0",
                                                    )}
                                                </small>
                                                {c.title}{" "}
                                                {c.edition && (
                                                    <small>{c.edition}</small>
                                                )}
                                            </a>
                                        ))}
                                        <a href="#record">
                                            <small>✦</small>Your record
                                        </a>
                                    </nav>
                                </>
                            ) : (
                                <p>
                                    Your {year} file has no entries.
                                    {emptyArchive
                                        ? " You can still open this year’s file."
                                        : " Create a gang to begin your story."}
                                </p>
                            )}
                        </>
                    )}
                </LiveRegion>
                <footer>
                    {index < 0 ? (
                        <a
                            className={emptyArchive ? "next" : undefined}
                            href={file.alternate}
                        >
                            {file.other} file
                        </a>
                    ) : (
                        <a href={"#" + previous}>← Back</a>
                    )}
                    {waiting ? (
                        <Button
                            className="next reveal"
                            onClick={() => setWaiting(false)}
                        >
                            Reveal now ↓
                        </Button>
                    ) : closing ? (
                        <Button className="next" onClick={() => window.print()}>
                            Print record
                        </Button>
                    ) : emptyArchive ? null : !file.edition ? (
                        <a className="next" href={file.create}>
                            Create a gang →
                        </a>
                    ) : (
                        <a className="next" href={"#" + (next?.id ?? "record")}>
                            {index < 0
                                ? "Open file"
                                : next
                                  ? "Next"
                                  : "Your record"}{" "}
                            →
                        </a>
                    )}
                </footer>
            </div>
        </section>
    );
}

export function Wrapped(file: WrappedProps) {
    const [hash, setHash] = useState(() => window.location.hash.slice(1));
    useEffect(() => {
        const sync = () => setHash(window.location.hash.slice(1));
        window.addEventListener("hashchange", sync);
        return () => window.removeEventListener("hashchange", sync);
    }, []);
    const index =
        hash === "record" && file.edition
            ? file.chapters.length
            : file.chapters.findIndex((c) => c.id === hash);
    return (
        <main className="enhanced">
            <Page key={index} file={file} index={index} />
        </main>
    );
}
