import {
    Fragment,
    useContext,
    useState,
    useRef,
    useEffect,
    type ReactNode,
} from "react";
import { Button, ButtonLink, Icon, Link, Spinner, Text } from "./index";
import { ActionMenu } from "./ActionMenu";
import cotton from "../generated/cotton.json";
import { FighterSeed, FighterTexture } from "../pixel-texture";
import { Tooltip } from "./Tooltip";
import {
    CardChoice,
    CardControlsContext,
    type CardChoiceControl,
} from "./CardChoice";

type Stat = {
    shortName: string;
    fullName: string;
    value: string;
    highlighted: boolean;
    firstOfGroup: boolean;
    explanation: string;
};
type CardAction = {
    label: string;
    target: string;
    tone: string;
    separatorBefore?: boolean;
};
type ItemChoice = {
    label: string;
    values: string[];
    controls?: CardChoiceControl[];
};
type Line = {
    key?: string;
    sourceName?: string;
    text: string;
    explanation: string;
    choices: ItemChoice[];
    actions?: CardAction[];
    tiers?: CardChoiceControl[];
};
type Part = { key?: string } & (
    | { kind: "names" | "gear"; lines: Line[] }
    | {
          kind: "counter";
          value: number;
          control?: {
              name: string;
              href: string;
              back: string;
              tallied: number;
              assignment: string;
              adjustHref?: string;
          };
      }
    | {
          kind: "choice";
          chosen: string | null;
          prompt: string;
          control?: CardChoiceControl;
      }
);
type Weapon = {
    key?: string;
    name: string;
    stats: Stat[];
    traits: Line[];
    profiles: {
        key?: string;
        name: string;
        stats: Stat[];
        traits: Line[];
        actions?: CardAction[];
    }[];
    accessories: Line[];
    choices: ItemChoice[];
    actions?: CardAction[];
    tiers?: CardChoiceControl[];
    accessorise?: CardAction | null;
};

export type ModelPreviewProps = {
    name: string;
    rating: number;
    profileName: string;
    ownerLine: string;
    typeLine: string;
    xp: number;
    xpTarget: number | string;
    statGroups: Stat[][];
    typeSpan: number;
    details: {
        key?: string;
        label: string;
        parts: Part[];
        editHref?: string;
    }[];
    weaponColumns: Stat[];
    weapons: Weapon[];
};

function object(value: unknown): value is Record<string, unknown> {
    return !!value && typeof value === "object" && !Array.isArray(value);
}
function strings(value: unknown): value is string[] {
    return (
        Array.isArray(value) && value.every((item) => typeof item === "string")
    );
}
function list(value: unknown, valid: (item: unknown) => boolean) {
    return Array.isArray(value) && value.every(valid);
}
function number(value: unknown): value is number {
    return typeof value === "number" && Number.isFinite(value);
}
function stat(value: unknown): boolean {
    return (
        object(value) &&
        typeof value.shortName === "string" &&
        typeof value.fullName === "string" &&
        typeof value.value === "string" &&
        typeof value.explanation === "string" &&
        typeof value.highlighted === "boolean" &&
        typeof value.firstOfGroup === "boolean"
    );
}
function itemChoice(value: unknown): boolean {
    return (
        object(value) &&
        typeof value.label === "string" &&
        strings(value.values)
    );
}
function line(value: unknown): boolean {
    return (
        object(value) &&
        typeof value.text === "string" &&
        typeof value.explanation === "string" &&
        list(value.choices, itemChoice)
    );
}
function part(value: unknown): boolean {
    if (!object(value)) return false;
    if (value.kind === "names" || value.kind === "gear")
        return list(value.lines, line);
    if (value.kind === "counter") return number(value.value);
    return (
        value.kind === "choice" &&
        typeof value.prompt === "string" &&
        (value.chosen === null || typeof value.chosen === "string")
    );
}
function weapon(value: unknown): boolean {
    return (
        object(value) &&
        typeof value.name === "string" &&
        list(value.stats, stat) &&
        list(value.traits, line) &&
        list(
            value.profiles,
            (profile) =>
                object(profile) &&
                typeof profile.name === "string" &&
                list(profile.stats, stat) &&
                list(profile.traits, line),
        ) &&
        list(value.accessories, line) &&
        list(value.choices, itemChoice)
    );
}

/** Reject malformed read responses before they enter the preview renderer. */
export function isModelPreview(value: unknown): value is ModelPreviewProps {
    return (
        object(value) &&
        typeof value.name === "string" &&
        number(value.rating) &&
        typeof value.profileName === "string" &&
        typeof value.ownerLine === "string" &&
        typeof value.typeLine === "string" &&
        number(value.xp) &&
        (typeof value.xpTarget === "string" || number(value.xpTarget)) &&
        list(value.statGroups, (group) => list(group, stat)) &&
        number(value.typeSpan) &&
        list(
            value.details,
            (detail) =>
                object(detail) &&
                typeof detail.label === "string" &&
                list(detail.parts, part),
        ) &&
        list(value.weaponColumns, stat) &&
        list(value.weapons, weapon)
    );
}

const recipe = cotton.modelPreview;

function Information({
    text,
    explanation,
    suffix = "",
    plain = false,
}: {
    text: string;
    explanation: string;
    suffix?: ReactNode;
    plain?: boolean;
}) {
    return explanation ? (
        <Tooltip label={explanation} size="sm" closeOnActivate={false}>
            <button
                type="button"
                className={`${plain ? "" : recipe.information} focus-ring`}
            >
                {text}
                {suffix}
            </button>
        </Tooltip>
    ) : (
        <span>
            {text}
            {suffix}
        </span>
    );
}

function TierControls({ choices }: { choices?: CardChoiceControl[] }) {
    return choices?.map((choice) => (
        <CardChoice
            key={choice.key}
            choice={choice}
            prompt={
                choice.href
                    ? choice.resolved
                        ? "Change tier"
                        : "Choose tier"
                    : ""
            }
        />
    ));
}
function CardActions({
    name,
    actions,
    accessory,
}: {
    name: string;
    actions?: CardAction[];
    accessory?: CardAction | null;
}) {
    if (!actions?.length && !accessory) return null;
    const entries = [...(accessory ? [accessory] : []), ...(actions || [])];
    return (
        <span className="flex shrink-0 items-center">
            <ActionMenu
                label={`More for ${name}`}
                trigger="inline-chevron"
                align="end"
                minWidth="10rem"
                items={entries.map((action, index) => ({
                    label: action.label,
                    href: action.target,
                    tone: action.tone === "danger" ? "danger" : "default",
                    separatorBefore:
                        !!action.separatorBefore ||
                        (!!accessory && index === 1),
                }))}
            />
        </span>
    );
}
function Names({ lines, suffix }: { lines: Line[]; suffix?: ReactNode }) {
    if (!lines.length) return <>—{suffix}</>;
    const interactive = lines.some(
        (line) => line.actions?.length || line.tiers?.length,
    );
    return (
        <>
            {lines.map((line, index) => (
                <Fragment key={line.key || index}>
                    <span
                        className={
                            interactive
                                ? "inline-flex max-w-full flex-wrap items-center gap-1"
                                : undefined
                        }
                    >
                        <Information
                            text={line.text}
                            explanation={line.explanation}
                            suffix={
                                index < lines.length - 1
                                    ? line.explanation
                                        ? ",\u00a0"
                                        : ", "
                                    : suffix
                            }
                        />
                        <TierControls choices={line.tiers} />
                        <CardActions name={line.text} actions={line.actions} />
                    </span>
                </Fragment>
            ))}
        </>
    );
}
function ItemChoices({
    choices,
    weapon = false,
    sourceName,
}: {
    choices: ItemChoice[];
    weapon?: boolean;
    sourceName?: string;
}) {
    const Tag = weapon ? "li" : "span";
    return choices.map((choice, index) => (
        <Tag
            key={index}
            className={
                weapon ? "flex flex-wrap items-center gap-2" : recipe.itemChoice
            }
        >
            <span className="min-w-0">
                {sourceName && `${sourceName} — `}
                {choice.label}:
            </span>{" "}
            {choice.values.map((value, i) => {
                const control = choice.controls?.[i];
                return (
                    <Fragment key={i}>
                        {i > 0 && ", "}
                        <span className="inline-flex items-center gap-1">
                            {value}
                            {control && (
                                <CardChoice
                                    choice={control}
                                    prompt={
                                        control.href
                                            ? control.resolved
                                                ? "Change"
                                                : "Choose"
                                            : ""
                                    }
                                />
                            )}
                        </span>
                    </Fragment>
                );
            })}
        </Tag>
    ));
}
function DetailPart({ part }: { part: Part }) {
    const controls = useContext(CardControlsContext);
    if (part.kind === "counter")
        return (
            <>
                <span className={recipe.counter}>{part.value}</span>
                {controls && part.control?.adjustHref && (
                    <ButtonLink
                        href={part.control.adjustHref}
                        size="xs"
                        className="n26-edit-link"
                        variant="text"
                        aria-label={`Edit ${part.control.name}`}
                    >
                        <Icon name="pencil" className="" />
                    </ButtonLink>
                )}
                {controls?.onTally &&
                    part.control?.href &&
                    !part.control.adjustHref && (
                        <span className="ms-1 inline-flex items-center gap-1 align-middle">
                            {([-1, 1] as const).map((change) => {
                                const counter = part.control!;
                                return (
                                    <Button
                                        key={change}
                                        data-counter-step={
                                            counter.assignment + ":" + change
                                        }
                                        type="button"
                                        size="xs"
                                        variant="default"
                                        className={cotton.modelCard.counterStep}
                                        disabled={
                                            (controls.countersFrozen ??
                                                controls.frozen) ||
                                            (change < 0 && !counter.tallied)
                                        }
                                        aria-label={
                                            change < 0
                                                ? `Take one off ${counter.name}`
                                                : `Add one to ${counter.name}`
                                        }
                                        onClick={() =>
                                            controls.onTally?.(
                                                counter.assignment,
                                                change,
                                                counter.name,
                                                counter.href,
                                            )
                                        }
                                    >
                                        <span aria-hidden="true">
                                            {change < 0 ? "−" : "+"}
                                        </span>
                                    </Button>
                                );
                            })}
                            <span className="ms-1 inline-flex size-3 shrink-0">
                                {controls.pendingTally ===
                                    part.control.assignment && (
                                    <Spinner
                                        label={`Saving ${part.control.name}`}
                                    />
                                )}
                            </span>
                        </span>
                    )}
            </>
        );
    if (part.kind === "choice")
        return (
            <CardChoice
                choice={part.control}
                value={part.chosen}
                prompt={part.prompt}
            />
        );
    if (
        controls &&
        part.kind === "gear" &&
        part.lines.some((line) => line.actions?.length || line.tiers?.length)
    )
        return (
            <ul className="flex flex-col gap-1">
                {part.lines.map((line, index) => (
                    <li key={line.key || index}>
                        <div className="flex flex-wrap items-center gap-1">
                            <Information
                                text={line.text}
                                explanation={line.explanation}
                            />
                            <TierControls choices={line.tiers} />
                            <CardActions
                                name={line.text}
                                actions={line.actions}
                            />
                        </div>
                        <ItemChoices choices={line.choices} />
                    </li>
                ))}
            </ul>
        );
    return (
        <>
            <Names lines={part.lines} />
            {part.kind === "gear" &&
                part.lines.map((line, index) =>
                    controls ? (
                        <span key={line.key || index}>
                            <ItemChoices
                                choices={line.choices}
                                sourceName={line.sourceName}
                            />
                        </span>
                    ) : (
                        line.choices.map((choice, i) => (
                            <span
                                key={`${index}:${i}`}
                                className={recipe.itemChoice}
                            >
                                {line.text} — {choice.label}:{" "}
                                {choice.values.join(", ")}
                            </span>
                        ))
                    ),
                )}
        </>
    );
}

function statClass(stat: Stat, index: number, tag: "th" | "td") {
    const variant = `${Number(index > 0 && stat.firstOfGroup)}${Number(stat.highlighted)}`;
    return recipe.stats[variant as keyof typeof recipe.stats][tag];
}

function StatHeadings({ stats }: { stats: Stat[] }) {
    return stats.map((stat, index) => (
        <th
            key={index}
            scope="col"
            title={stat.fullName}
            className={statClass(stat, index, "th")}
        >
            {stat.shortName}
        </th>
    ));
}

function StatValues({ stats }: { stats: Stat[] }) {
    return stats.map((stat, index) => (
        <td key={index} className={statClass(stat, index, "td")}>
            {stat.explanation ? (
                <span className={recipe.changed}>
                    <Information
                        text={stat.value}
                        explanation={stat.explanation}
                    />
                </span>
            ) : (
                stat.value
            )}
        </td>
    ));
}

// WebKit skips horizontal scroll areas during keyboard navigation. Give
// each table a stop only while some columns are outside the card.
function CardTableScroll({
    label,
    className,
    children,
}: {
    label: string;
    className: string;
    children: ReactNode;
}) {
    const root = useRef<HTMLDivElement>(null);
    const [overflow, setOverflow] = useState(false);
    useEffect(() => {
        const node = root.current;
        if (!node || typeof ResizeObserver === "undefined") return;
        const observer = new ResizeObserver(() =>
            setOverflow(node.scrollWidth > node.clientWidth),
        );
        observer.observe(node);
        if (node.firstElementChild) observer.observe(node.firstElementChild);
        return () => observer.disconnect();
    }, []);
    return (
        <div
            ref={root}
            className={`${className} focus-ring`}
            role={overflow ? "group" : undefined}
            aria-label={overflow ? label : undefined}
            tabIndex={overflow ? 0 : undefined}
        >
            {children}
        </div>
    );
}

function Weapons({ weapons, columns }: { weapons: Weapon[]; columns: Stat[] }) {
    if (!weapons.length) return null;
    // Full-width Cotton rows span implicit columns as well as the headings.
    const tableSpan = 99;
    return (
        <CardTableScroll label="Weapons" className={recipe.weaponRoot}>
            <table className={recipe.table} aria-label="Weapons">
                <thead className={recipe.weaponHeaderRow}>
                    <tr>
                        <th scope="col" className={recipe.weaponHeader}>
                            Weapons
                        </th>
                        <StatHeadings stats={columns} />
                    </tr>
                </thead>
                <tbody className={recipe.weaponBody}>
                    {weapons.map((weapon, index) => (
                        <Fragment key={weapon.key || index}>
                            <tr
                                className={
                                    index ? recipe.weaponDivider : undefined
                                }
                            >
                                <td
                                    colSpan={
                                        weapon.stats.length ? 1 : tableSpan
                                    }
                                    className={
                                        weapon.stats.length
                                            ? recipe.weaponName
                                            : recipe.weaponNoStats
                                    }
                                >
                                    <span className={recipe.weaponNameGroup}>
                                        <span className={recipe.names}>
                                            {weapon.name}
                                        </span>
                                        <TierControls choices={weapon.tiers} />
                                        <CardActions
                                            name={weapon.name}
                                            actions={weapon.actions}
                                            accessory={weapon.accessorise}
                                        />
                                    </span>
                                </td>
                                <StatValues stats={weapon.stats} />
                            </tr>
                            {!!weapon.traits.length && (
                                <tr>
                                    {!!weapon.stats.length && <td />}
                                    <td
                                        colSpan={
                                            weapon.stats.length || tableSpan
                                        }
                                        className={recipe.weaponTraits}
                                    >
                                        <Names lines={weapon.traits} />
                                    </td>
                                </tr>
                            )}
                            {weapon.profiles.map((profile, profileIndex) => (
                                <Fragment key={profile.key || profileIndex}>
                                    <tr>
                                        <td className={recipe.weaponName}>
                                            <span
                                                className={
                                                    recipe.weaponProfileName
                                                }
                                            >
                                                <span
                                                    className={
                                                        recipe.weaponProfileText
                                                    }
                                                >
                                                    <span aria-hidden="true">
                                                        -
                                                    </span>
                                                    <span>{profile.name}</span>
                                                </span>
                                                <CardActions
                                                    name={profile.name}
                                                    actions={profile.actions}
                                                />
                                            </span>
                                        </td>
                                        <StatValues stats={profile.stats} />
                                    </tr>
                                    {!!profile.traits.length && (
                                        <tr>
                                            <td />
                                            <td
                                                colSpan={
                                                    profile.stats.length || 1
                                                }
                                                className={recipe.weaponTraits}
                                            >
                                                <Names lines={profile.traits} />
                                            </td>
                                        </tr>
                                    )}
                                </Fragment>
                            ))}
                            {!!weapon.accessories.length && (
                                <tr>
                                    <td
                                        colSpan={tableSpan}
                                        className={recipe.weaponExtra}
                                    >
                                        {weapon.accessories.some(
                                            (line) => line.actions?.length,
                                        ) ? (
                                            <ul
                                                className={recipe.weaponChoices}
                                            >
                                                {weapon.accessories.map(
                                                    (line, i) => (
                                                        <li
                                                            key={line.key || i}
                                                            className="flex items-center gap-2"
                                                        >
                                                            <span className="min-w-0">
                                                                <span aria-hidden="true">
                                                                    +
                                                                </span>{" "}
                                                                <Information
                                                                    text={
                                                                        line.text
                                                                    }
                                                                    explanation={
                                                                        line.explanation
                                                                    }
                                                                />
                                                            </span>
                                                            <CardActions
                                                                name={line.text}
                                                                actions={
                                                                    line.actions
                                                                }
                                                            />
                                                        </li>
                                                    ),
                                                )}
                                            </ul>
                                        ) : (
                                            <span
                                                className={recipe.accessories}
                                            >
                                                <span aria-hidden="true">
                                                    +
                                                </span>{" "}
                                                <Names
                                                    lines={weapon.accessories}
                                                />
                                            </span>
                                        )}
                                    </td>
                                </tr>
                            )}
                            {!!weapon.choices.length && (
                                <tr>
                                    <td
                                        colSpan={tableSpan}
                                        className={recipe.weaponExtra}
                                    >
                                        <ul className={recipe.weaponChoices}>
                                            <ItemChoices
                                                choices={weapon.choices}
                                                weapon
                                            />
                                        </ul>
                                    </td>
                                </tr>
                            )}
                        </Fragment>
                    ))}
                </tbody>
            </table>
        </CardTableScroll>
    );
}

/** Shared card facts; stored-card controls are supplied by the workflow owner. */
export function ModelPreview(
    props: ModelPreviewProps & {
        children?: ReactNode;
        presentation?: {
            fighterId: string;
            plain: boolean;
            toolsInTabs: boolean;
            label: string;
            editHref?: string;
            renameAction: ReactNode;
            ownerAction: ReactNode;
            profileExtra: ReactNode;
            figures: ReactNode;
            actions: ReactNode;
            dead: boolean;
        };
    },
) {
    const fighterId = props.presentation?.fighterId;
    const seed = props.presentation?.plain
        ? null
        : fighterId || props.profileName || props.name;
    const preview = (
        <div
            className={`n26-model-card ${recipe.root} ${props.presentation?.dead ? "opacity-60" : ""}`}
            id={fighterId ? `model-${fighterId}` : undefined}
            tabIndex={fighterId ? -1 : undefined}
            role="region"
            aria-label={props.presentation?.label || `${props.name} preview`}
        >
            <div className={recipe.header}>
                <FighterTexture part="header" />
                <div className={recipe.headerGrid}>
                    <div className={recipe.heading}>
                        <div className={recipe.name}>
                            {props.presentation?.renameAction}
                            {props.presentation?.editHref ? (
                                <Link
                                    href={props.presentation.editHref}
                                    tone="current"
                                    className="n26-row-link"
                                    aria-label={`Edit ${props.name}`}
                                >
                                    {props.name}
                                </Link>
                            ) : (
                                props.name
                            )}
                            {props.presentation?.ownerAction}
                        </div>
                    </div>
                    <div className={recipe.profilePosition}>
                        {props.profileName && (
                            <div className={recipe.profile}>
                                {props.profileName}
                            </div>
                        )}
                        {props.presentation?.profileExtra}
                        {props.ownerLine && (
                            <Text as="div" variant="supporting">
                                {props.ownerLine}
                            </Text>
                        )}
                    </div>
                    <div className={recipe.figures}>
                        {props.presentation?.figures ?? (
                            <Information
                                plain
                                text={`${props.rating}¢`}
                                explanation="Rating, including weapons and wargear"
                            />
                        )}
                    </div>
                    {props.presentation?.actions}
                </div>
            </div>
            {props.presentation?.toolsInTabs && props.children ? (
                props.children
            ) : (
                <div className="n26-model-card-body">
                    <FighterTexture part="body" />
                    {props.children ?? <ModelCardBody {...props} />}
                </div>
            )}
        </div>
    );
    return <FighterSeed.Provider value={seed}>{preview}</FighterSeed.Provider>;
}

export function ModelCardBody(props: ModelPreviewProps) {
    return (
        <>
            <CardTableScroll
                label="Characteristics"
                className={recipe.statRoot}
            >
                <table className={recipe.table} aria-label="Characteristics">
                    <tbody>
                        {props.statGroups.map((group, index) => {
                            const last = index === props.statGroups.length - 1;
                            const showType = last && !!props.typeLine;
                            return (
                                <Fragment key={index}>
                                    <tr>
                                        <StatHeadings stats={group} />
                                        {showType && (
                                            <>
                                                <th
                                                    scope="col"
                                                    colSpan={props.typeSpan}
                                                    className={
                                                        recipe.typeHeader
                                                    }
                                                >
                                                    Type
                                                </th>
                                                <th
                                                    scope="col"
                                                    className={
                                                        recipe.typeHeader
                                                    }
                                                >
                                                    XP
                                                </th>
                                            </>
                                        )}
                                    </tr>
                                    <tr
                                        className={
                                            !last
                                                ? recipe.statRowDivider
                                                : undefined
                                        }
                                    >
                                        <StatValues stats={group} />
                                        {showType && (
                                            <>
                                                <td
                                                    colSpan={props.typeSpan}
                                                    className={recipe.typeCell}
                                                >
                                                    {props.typeLine}
                                                </td>
                                                <td className={recipe.xpCell}>
                                                    {props.xpTarget !== "" ? (
                                                        <span
                                                            className={
                                                                recipe.xpPair
                                                            }
                                                        >
                                                            <Information
                                                                plain
                                                                text={String(
                                                                    props.xp,
                                                                )}
                                                                explanation="Current"
                                                            />
                                                            <span
                                                                className={
                                                                    recipe.muted
                                                                }
                                                            >
                                                                /
                                                            </span>
                                                            <span
                                                                className={
                                                                    recipe.muted
                                                                }
                                                            >
                                                                <Information
                                                                    plain
                                                                    text={String(
                                                                        props.xpTarget,
                                                                    )}
                                                                    explanation="Target"
                                                                />
                                                            </span>
                                                        </span>
                                                    ) : (
                                                        props.xp
                                                    )}
                                                </td>
                                            </>
                                        )}
                                    </tr>
                                </Fragment>
                            );
                        })}
                    </tbody>
                </table>
            </CardTableScroll>
            <dl className={recipe.details}>
                {props.details.map((row, index) => (
                    <Fragment key={row.key || index}>
                        <dt className={recipe.detailLabel}>
                            {row.label}
                            {row.editHref && (
                                <ButtonLink
                                    href={row.editHref}
                                    variant="text"
                                    size="xs"
                                    className="n26-edit-link"
                                    aria-label="Edit skills & powers"
                                    title="Edit skills & powers"
                                >
                                    <Icon name="pencil" className="" />
                                </ButtonLink>
                            )}
                        </dt>
                        <dd className={recipe.detailValue}>
                            {row.parts.map((part, partIndex) => {
                                const Tag =
                                    part.kind === "gear" ? "div" : "span";
                                const next = row.parts[partIndex + 1];
                                const beforeButton =
                                    partIndex === row.parts.length - 2 &&
                                    next.kind === "choice" &&
                                    next.control?.href;
                                const separator = partIndex <
                                    row.parts.length - 1 && (
                                    <span
                                        className={recipe.separator}
                                        aria-hidden={
                                            part.kind === "names" || undefined
                                        }
                                    >
                                        {beforeButton ? null : ","}
                                    </span>
                                );
                                return (
                                    <Tag
                                        key={part.key || partIndex}
                                        className={
                                            part.kind === "gear"
                                                ? recipe.gearPart
                                                : recipe.part
                                        }
                                    >
                                        {part.kind === "names" ? (
                                            // The final name can itself be a tooltip. Keep its comma inside the trigger.
                                            <span className={recipe.names}>
                                                <Names
                                                    lines={part.lines}
                                                    suffix={separator}
                                                />
                                            </span>
                                        ) : part.kind === "gear" ? (
                                            // The value is the flex item, so the box baseline stays on its first line.
                                            <div className={recipe.names}>
                                                <DetailPart part={part} />
                                            </div>
                                        ) : (
                                            <DetailPart part={part} />
                                        )}
                                        {part.kind !== "names" && separator}
                                    </Tag>
                                );
                            })}
                        </dd>
                    </Fragment>
                ))}
            </dl>
            <Weapons weapons={props.weapons} columns={props.weaponColumns} />
        </>
    );
}
