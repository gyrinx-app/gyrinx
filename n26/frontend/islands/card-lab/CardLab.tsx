import {
    useState,
    useRef,
    useLayoutEffect,
    type ReactNode,
    type CSSProperties,
} from "react";
import {
    SectionHeading,
    Stack,
    InlineGroup,
    Text,
    StatusText,
    Button,
    Checkbox,
    Field,
    Input,
    NativeSelect,
    SheetMember,
    ModelCard,
    CardControlsContext,
    type Member,
    type ModelCardData,
} from "../../ui";
import { Reference } from "./Reference";

type Selection = {
    key: string;
    kit: string;
    owner: Member;
    visitor: Member;
    edit: ModelCardData;
};
type Example = {
    label: string;
    selections: Selection[];
    statuses: {
        value: string;
        label: string;
        colour: ModelCardData["stored"]["statusColour"];
    }[];
};
export type CardLabProps = { cases: Example[]; colours: string[] };
const widths = [288, 358, 430, 568];
const portrait = (97 * 96) / 25.4,
    landscape = (((297 - 12 - 8) / 3) * 96) / 25.4;
const modes = ["Logged out", "Owner", "Edit view"] as const;

function Column({ title, children }: { title: string; children: ReactNode }) {
    const holder = useRef<HTMLDivElement>(null);
    const [measure, set] = useState("");
    useLayoutEffect(() => {
        const el = holder.current!;
        const update = () => {
            const clipped = Array.from(
                el.querySelectorAll(
                    ".n26-print-card-title,.n26-print-card-sub,.gang-name-part,.gang-profile-type",
                ),
            ).some((node) => node.scrollWidth > node.clientWidth + 1);
            set(
                Math.round(el.getBoundingClientRect().height) +
                    "px tall" +
                    (clipped ? " · Text clipped" : ""),
            );
        };
        const observer = new ResizeObserver(update);
        observer.observe(el);
        update();
        return () => observer.disconnect();
    }, [children]);
    return (
        <section>
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-1">
                <SectionHeading level={2} variant="card">
                    {title}
                </SectionHeading>
                <Text as="span" variant="caption">
                    {measure}
                </Text>
            </div>
            <div ref={holder}>{children}</div>
        </section>
    );
}

// Use the exact print template. Overrides are plain text, never parsed markup.
function Paper({
    sample,
    card,
    notes,
}: {
    sample: string;
    card: ModelCardData;
    notes: boolean;
}) {
    const ref = useRef<HTMLDivElement>(null);
    useLayoutEffect(() => {
        const template = document.getElementById(
            "paper-" + sample,
        ) as HTMLTemplateElement;
        const node = template.content.cloneNode(true) as DocumentFragment;
        const title = node.querySelector<HTMLElement>(".n26-print-card-title")!;
        title.title = title.textContent = card.name;
        const subtitle = node.querySelector<HTMLElement>(
            ".n26-print-card-sub",
        )!;
        subtitle.title = subtitle.textContent = [
            card.stored.statusLabel,
            subtitle.textContent,
        ]
            .filter(Boolean)
            .join(" · ");
        if (!notes) node.querySelector(".n26-print-card-foot")?.remove();
        if (!card.stored.imageHref)
            node.querySelector(".n26-print-photo")?.remove();
        ref.current!.replaceChildren(node);
    }, [
        sample,
        card.name,
        card.stored.statusLabel,
        card.stored.imageHref,
        notes,
    ]);
    return (
        <div
            className="n26-print-sheet w-full! [--print-gutter:0mm]"
            ref={ref}
        />
    );
}

export function CardLab({ cases, colours }: CardLabProps) {
    const [index, select] = useState(0),
        [kit, choose] = useState(0),
        [mode, view] = useState<(typeof modes)[number]>("Owner");
    const [name, rename] = useState(""),
        [status, mark] = useState(""),
        [colour, tint] = useState("sky");
    const [picture, show] = useState(true),
        [notes, write] = useState(true),
        [square, flatten] = useState(false);
    const [stack, arrange] = useState(window.innerWidth < 900),
        [size, resize] = useState(0),
        [room, measure] = useState(1080);
    const [message, notify] = useState("");
    const stage = useRef<HTMLDivElement>(null);
    useLayoutEffect(() => {
        const observer = new ResizeObserver(([entry]) =>
            measure(entry.contentRect.width),
        );
        observer.observe(stage.current!);
        return () => observer.disconnect();
    }, []);
    const width =
        size ||
        Math.min(
            720,
            Math.max(260, Math.floor(stack ? room : (room - 32) / 3)),
        );
    const fighter = cases[index],
        sample = fighter.selections[kit],
        reader = mode === "Logged out",
        editing = mode === "Edit view";
    const member = reader ? sample.visitor : sample.owner;
    const base = editing ? sample.edit : member.card;
    const override = fighter.statuses.find((item) => item.value === status);
    const card = {
        ...base,
        name: name || base.name,
        stored: {
            ...base.stored,
            imageHref: picture ? base.stored.imageHref : "",
            ...(override && {
                status: override.value,
                statusLabel: override.value === "active" ? "" : override.label,
                statusColour: override.colour,
            }),
        },
    };
    function change(next: number) {
        select(next);
        choose(0);
        rename("");
        mark("");
        notify("");
        show(next === 0 || cases[next].selections.length > 1);
    }
    function reset() {
        change(0);
        view("Owner");
        resize(0);
        arrange(window.innerWidth < 900);
        write(true);
        flatten(false);
        tint("sky");
    }
    const controls = {
        csrfToken: "",
        frozen: false,
        onChoiceVisibility: reader
            ? undefined
            : () => notify("Choice controls are previews."),
    };
    return (
        <Stack spacing="roomy">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <Field label="Fighter" htmlFor="lab-model">
                    <NativeSelect
                        id="lab-model"
                        value={index}
                        onChange={(e) => change(+e.target.value)}
                    >
                        {cases.map((row, i) => (
                            <option key={row.label} value={i}>
                                {
                                    row.selections[0].owner.card.name.split(
                                        ",",
                                    )[0]
                                }{" "}
                                · {row.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
                <Field label="Viewing as" htmlFor="lab-view">
                    <NativeSelect
                        id="lab-view"
                        value={mode}
                        onChange={(e) => {
                            view(modes[e.target.selectedIndex]);
                            choose(0);
                            notify("");
                        }}
                    >
                        {modes.map((m) => (
                            <option key={m}>{m}</option>
                        ))}
                    </NativeSelect>
                </Field>
                <Field label="Test name" htmlFor="lab-name">
                    <Input
                        id="lab-name"
                        value={name}
                        placeholder={base.name}
                        onChange={(e) => rename(e.target.value)}
                    />
                </Field>
                <Field label="Test status" htmlFor="lab-status">
                    <NativeSelect
                        id="lab-status"
                        value={status}
                        onChange={(e) => mark(e.target.value)}
                    >
                        <option value="">
                            Saved · {base.stored.statusLabel || "Active"}
                        </option>
                        {fighter.statuses.map((item) => (
                            <option key={item.value} value={item.value}>
                                {item.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            </div>
            <InlineGroup>
                <Text
                    as="label"
                    variant="small"
                    className="flex grow items-center gap-3"
                >
                    Card width{" "}
                    <span className="tabular-nums">{Math.round(width)}px</span>
                    <div className="min-w-24 grow">
                        <Input
                            className="accent-accent border-0! p-0! bg-transparent!"
                            type="range"
                            min="260"
                            max="720"
                            value={width}
                            onChange={(e) => resize(+e.target.value)}
                        />
                    </div>
                </Text>
                {[0, ...widths, portrait, landscape].map((w) => (
                    <Button
                        key={w}
                        type="button"
                        size="xs"
                        variant={w === size ? "primary" : "ghost"}
                        aria-pressed={size === w}
                        onClick={() => resize(w)}
                    >
                        {w === 0
                            ? "Fit"
                            : w === portrait
                              ? "A4 portrait"
                              : w === landscape
                                ? "A4 landscape"
                                : w}
                    </Button>
                ))}
                <Button size="xs" type="button" onClick={() => arrange(!stack)}>
                    {stack ? "Side by side" : "Stack cards"}
                </Button>
                <Button size="xs" type="button" variant="ghost" onClick={reset}>
                    Reset
                </Button>
            </InlineGroup>
            <Text
                as="div"
                variant="small"
                className="flex flex-wrap items-center gap-4"
            >
                {!reader && fighter.selections.length > 1 && (
                    <label>
                        Equipment{" "}
                        <NativeSelect
                            id="lab-kit"
                            controlSize="sm"
                            value={kit}
                            onChange={(e) => choose(+e.target.value)}
                        >
                            {fighter.selections.map((s, i) => (
                                <option key={s.key} value={i}>
                                    {s.kit} · {s.owner.card.rating}¢
                                </option>
                            ))}
                        </NativeSelect>
                    </label>
                )}
                <label>
                    <Checkbox
                        checked={picture}
                        onChange={(e) => show(e.target.checked)}
                    />{" "}
                    Portrait
                </label>
                <label>
                    <Checkbox
                        checked={square}
                        onChange={(e) => flatten(e.target.checked)}
                    />{" "}
                    Force square corners
                </label>
                {!reader && (
                    <label>
                        <Checkbox
                            checked={notes}
                            onChange={(e) => write(e.target.checked)}
                        />{" "}
                        Print notes and portrait
                    </label>
                )}
                <label className="flex items-center gap-2">
                    Prototype colour{" "}
                    <NativeSelect
                        className="w-auto!"
                        controlSize="sm"
                        value={colour}
                        onChange={(e) => tint(e.target.value)}
                    >
                        {colours.map((c) => (
                            <option key={c}>{c}</option>
                        ))}
                    </NativeSelect>
                </label>
            </Text>
            <StatusText>
                {message ||
                    "Name and status overrides are visual only. Ratings follow the selected equipment."}
            </StatusText>
            <div
                ref={stage}
                className="overflow-x-auto pb-4"
                data-square={square || !CSS.supports("corner-shape", "bevel")}
                onSubmitCapture={(e) => e.preventDefault()}
                onClick={(e) => {
                    const link = (e.target as Element).closest("a");
                    if (!link) return;
                    e.preventDefault();
                    const label =
                        link.getAttribute("aria-label") ||
                        link.textContent.trim();
                    if (label === "Edit") view("Edit view");
                    else if (
                        label === "Model cards" &&
                        fighter.selections.length > 1
                    )
                        document
                            .querySelector<HTMLSelectElement>("#lab-kit")
                            ?.focus();
                    else notify(label + " · Preview only. No changes saved.");
                }}
            >
                <div
                    key={sample.key + mode}
                    className="n26-lab-grid"
                    style={
                        {
                            "--lab-width": width + "px",
                            gridTemplateColumns: stack
                                ? "var(--lab-width)"
                                : "repeat(3, var(--lab-width))",
                        } as CSSProperties
                    }
                >
                    <CardControlsContext.Provider value={controls}>
                        <Column title="Current N26">
                            {editing ? (
                                <ModelCard card={card} {...controls} />
                            ) : (
                                <SheetMember
                                    member={{ ...member, card }}
                                    pending=""
                                    frozen={false}
                                    csrfToken=""
                                    openStatus={(e) => {
                                        e.preventDefault();
                                        document
                                            .getElementById("lab-status")
                                            ?.focus();
                                    }}
                                />
                            )}
                        </Column>
                        <Column title="Louis · #3288">
                            <Reference
                                {...{ card, member, colour, editing, reader }}
                            />
                        </Column>
                        <Column title="N26 print">
                            <Paper
                                sample={sample.key}
                                card={card}
                                notes={notes && !reader}
                            />
                        </Column>
                    </CardControlsContext.Provider>
                </div>
            </div>
            <Text variant="caption">
                The middle card adapts the{" "}
                <a
                    className="underline"
                    href="https://github.com/gyrinx-app/gyrinx/pull/3288"
                >
                    design exploration
                </a>{" "}
                to the current card body. The print sample uses the gang print
                template. A4 presets use two portrait or three landscape
                columns.
            </Text>
        </Stack>
    );
}
