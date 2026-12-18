import { Fragment, type CSSProperties, type ReactNode } from "react";
import {
    Button,
    Icon,
    Link,
    RichText,
    SplitRow,
    type RichTextNode,
} from "../../ui";

export type PrintPart =
    | { kind: "text"; text: string }
    | { kind: "names"; label: string; names: string[] };

export type PrintGroup = {
    label: string;
    text: string;
    parts: PrintPart[];
};

type StatCell = {
    shortName: string;
    value: string;
    highlighted: boolean;
    modified: boolean;
};

type WeaponCell = { value: string; firstOfGroup: boolean };

type PrintWeapon = {
    name: string;
    subname: string;
    stats: WeaponCell[] | null;
    traits: string[];
    profiles: { name: string; stats: WeaponCell[]; traits: string[] }[];
};

export type PrintGangProps = {
    page: string;
    orientation: string;
    margin: string;
    gridColumns: number;
    toolbar: {
        label: string;
        backHref: string;
        backLabel: string;
    } | null;
    header: {
        title: string;
        subtitle: string;
        badge: string;
        columns: { label: string; value: string }[][];
    } | null;
    campaign: { title: string; columns: PrintGroup[][] } | null;
    notes: RichTextNode[] | null;
    stash: {
        badge: string;
        rows: { name: string; kind: string; rating: string }[];
    } | null;
    models: {
        title: string;
        subtitle: string;
        badge: string;
        absent: string;
        statline: StatCell[][] | null;
        typeLine: string;
        xp: string;
        weapons: {
            columns: {
                shortName: string;
                fullName: string;
                firstOfGroup: boolean;
            }[];
            rows: PrintWeapon[];
        } | null;
        columns: PrintGroup[][];
        missing: string;
        override: string;
        foot: {
            notes: RichTextNode[];
            writeInLabel: string;
            imageUrl: string;
            imageAlt: string;
        } | null;
    }[];
};

const columnGap = { "--print-columns-gap": "3mm" } as CSSProperties;

function orientationOf(value: string) {
    return value === "landscape" ? "landscape" : "portrait";
}

function Entry({ label, children }: { label: string; children: ReactNode }) {
    return (
        <div className="n26-print-entry">
            {label ? (
                <div className="n26-print-label n26-print-entry-label">
                    {label}
                </div>
            ) : null}
            <div className="n26-print-entry-value">{children}</div>
        </div>
    );
}

function NameList({ label, names }: { label: string; names: string[] }) {
    return (
        <ul role="list" aria-label={label} className="n26-name-list">
            {names.map((name, index) => (
                <li key={`${index}-${name}`}>
                    {index > 0 ? <span aria-hidden="true">·</span> : null}
                    <span>{name}</span>
                </li>
            ))}
        </ul>
    );
}

function GroupValue({ group }: { group: PrintGroup }) {
    if (!group.parts.length) return group.text;
    return group.parts.map((part, index) => (
        <span key={index}>
            {part.kind === "names" ? (
                <NameList label={part.label} names={part.names} />
            ) : (
                part.text
            )}
            {index < group.parts.length - 1 ? ", " : null}
        </span>
    ));
}

function Card({
    title = "",
    subtitle = "",
    badge = "",
    children,
}: {
    title?: string;
    subtitle?: string;
    badge?: string;
    children?: ReactNode;
}) {
    return (
        <div className="n26-print-card">
            {title || badge ? (
                <div className="n26-print-card-head">
                    <div className="n26-print-card-headings">
                        {title ? (
                            <div className="n26-print-card-title">{title}</div>
                        ) : null}
                        {subtitle ? (
                            <div className="n26-print-card-sub">{subtitle}</div>
                        ) : null}
                    </div>
                    {badge ? (
                        <div className="n26-print-card-badge">{badge}</div>
                    ) : null}
                </div>
            ) : null}
            {children}
        </div>
    );
}

function ValueColumns({
    columns,
}: {
    columns: { label: string; value: string }[][];
}) {
    return (
        <div className="n26-print-columns" style={columnGap}>
            {columns.map((column, index) => (
                <div className="n26-print-column" key={index}>
                    {column.map((entry) => (
                        <Entry key={entry.label} label={entry.label}>
                            {entry.value}
                        </Entry>
                    ))}
                </div>
            ))}
        </div>
    );
}

function GroupColumns({
    columns,
    spaced = false,
}: {
    columns: PrintGroup[][];
    spaced?: boolean;
}) {
    if (!columns.length) return null;
    return (
        <div
            className={
                spaced ? "n26-print-columns n26-print-mt" : "n26-print-columns"
            }
            style={columnGap}
        >
            {columns.map((column, index) => (
                <div className="n26-print-column" key={index}>
                    {column.map((group, groupIndex) => (
                        <Entry key={groupIndex} label={group.label}>
                            <GroupValue group={group} />
                        </Entry>
                    ))}
                </div>
            ))}
        </div>
    );
}

function centered(firstOfGroup: boolean) {
    return firstOfGroup ? "is-centered is-group" : "is-centered";
}

function StatlineTable(props: {
    groups: StatCell[][];
    typeLine: string;
    xp: string;
}) {
    const wide = props.groups[0]?.length ?? 0;
    return (
        <table className="n26-print-statline n26-print-bleed">
            <tbody>
                {props.groups.map((group, index) => {
                    const last = index === props.groups.length - 1;
                    const span = Math.max(1, wide - group.length - 1);
                    const showType = last && Boolean(props.typeLine);
                    return (
                        <Fragment key={index}>
                            <tr>
                                {group.map((cell) => (
                                    <th
                                        key={cell.shortName}
                                        scope="col"
                                        className={
                                            cell.highlighted
                                                ? "is-hl"
                                                : undefined
                                        }
                                    >
                                        {cell.shortName}
                                    </th>
                                ))}
                                {showType ? (
                                    <>
                                        <th
                                            scope="col"
                                            colSpan={span}
                                            className="is-group"
                                        >
                                            Type
                                        </th>
                                        <th scope="col" className="is-group">
                                            XP
                                        </th>
                                    </>
                                ) : null}
                            </tr>
                            <tr
                                key={`${index}-value`}
                                className={last ? undefined : "is-pairend"}
                            >
                                {group.map((cell) => (
                                    <td
                                        key={cell.shortName}
                                        className={
                                            cell.highlighted
                                                ? "is-hl"
                                                : undefined
                                        }
                                    >
                                        {cell.modified ? (
                                            <span className="is-modified">
                                                {cell.value}
                                            </span>
                                        ) : (
                                            cell.value
                                        )}
                                    </td>
                                ))}
                                {showType ? (
                                    <>
                                        <td
                                            colSpan={span}
                                            className="is-group is-typeline"
                                        >
                                            {props.typeLine}
                                        </td>
                                        <td className="is-group">{props.xp}</td>
                                    </>
                                ) : null}
                            </tr>
                        </Fragment>
                    );
                })}
            </tbody>
        </table>
    );
}

function Traits({
    names,
    span,
    lead,
}: {
    names: string[];
    span: number;
    lead: boolean;
}) {
    if (!names.length) return null;
    return (
        <tr>
            {lead ? <td /> : null}
            <td colSpan={span} className="n26-print-traits">
                {names.join(", ")}
            </td>
        </tr>
    );
}

function Weapons({
    weapons,
}: {
    weapons: NonNullable<PrintGangProps["models"][number]["weapons"]>;
}) {
    const span = weapons.columns.length + 1;
    return (
        <table className="n26-print-table n26-print-bleed is-grouped">
            <thead>
                <tr>
                    <th style={{ width: "40%" }}>Weapon</th>
                    {weapons.columns.map((cell) => (
                        <th
                            key={cell.shortName}
                            className={centered(cell.firstOfGroup)}
                            title={cell.fullName}
                        >
                            {cell.shortName}
                        </th>
                    ))}
                </tr>
            </thead>
            {weapons.rows.map((weapon, weaponIndex) => (
                <tbody key={weaponIndex}>
                    <tr
                        className={
                            weapon.traits.length || !weapon.stats
                                ? "is-continued"
                                : undefined
                        }
                    >
                        <td colSpan={weapon.stats ? undefined : span}>
                            {weapon.name}
                            {weapon.subname ? (
                                <>
                                    {" "}
                                    <span className="n26-print-subname">
                                        {weapon.subname}
                                    </span>
                                </>
                            ) : null}
                        </td>
                        {weapon.stats?.map((cell, index) => (
                            <td
                                key={index}
                                className={centered(cell.firstOfGroup)}
                            >
                                {cell.value}
                            </td>
                        ))}
                    </tr>
                    <Traits
                        names={weapon.traits}
                        span={weapon.stats ? weapon.stats.length : span}
                        lead={Boolean(weapon.stats)}
                    />
                    {weapon.profiles.map((profile, profileIndex) => (
                        <Fragment key={`${profileIndex}-${profile.name}`}>
                            <tr
                                className={
                                    profile.traits.length
                                        ? "is-continued"
                                        : undefined
                                }
                            >
                                <td>
                                    <span className="n26-print-subname">
                                        {profile.name}
                                    </span>
                                </td>
                                {profile.stats.map((cell, index) => (
                                    <td
                                        key={index}
                                        className={centered(cell.firstOfGroup)}
                                    >
                                        {cell.value}
                                    </td>
                                ))}
                            </tr>
                            <Traits
                                names={profile.traits}
                                span={profile.stats.length}
                                lead
                            />
                        </Fragment>
                    ))}
                </tbody>
            ))}
        </table>
    );
}

function Foot({
    foot,
}: {
    foot: NonNullable<PrintGangProps["models"][number]["foot"]>;
}) {
    return (
        <div className="n26-print-foot">
            <div className="n26-print-foot-fields">
                {foot.notes.length ? (
                    <div className="n26-print-notes">
                        <div className="n26-print-label">Notes</div>
                        <RichText
                            content={foot.notes}
                            className="n26-print-notes-body"
                        />
                    </div>
                ) : null}
                <div
                    className="n26-print-field"
                    style={{ "--print-field-h": "10mm" } as CSSProperties}
                >
                    {foot.writeInLabel ? (
                        <div className="n26-print-label n26-print-field-label">
                            {foot.writeInLabel}
                        </div>
                    ) : null}
                    <div className="n26-print-field-box" />
                </div>
            </div>
            {foot.imageUrl ? (
                <div className="n26-print-photo">
                    <img src={foot.imageUrl} alt={foot.imageAlt} />
                </div>
            ) : null}
        </div>
    );
}

function ModelCard({ model }: { model: PrintGangProps["models"][number] }) {
    return (
        <Card title={model.title} subtitle={model.subtitle} badge={model.badge}>
            {model.absent ? (
                model.absent
            ) : (
                <>
                    {model.statline ? (
                        <StatlineTable
                            groups={model.statline}
                            typeLine={model.typeLine}
                            xp={model.xp}
                        />
                    ) : null}
                    {model.weapons ? <Weapons weapons={model.weapons} /> : null}
                    <GroupColumns columns={model.columns} spaced />
                    {model.missing ? (
                        <p className="n26-print-mt">{model.missing}</p>
                    ) : null}
                    {model.override ? (
                        <p className="n26-print-mt">{model.override}</p>
                    ) : null}
                    {model.foot ? <Foot foot={model.foot} /> : null}
                </>
            )}
        </Card>
    );
}

export function PrintGang(props: PrintGangProps) {
    const orientation = orientationOf(props.orientation);
    const { toolbar } = props;
    return (
        <>
            <style>{`@page { size: ${props.page} ${orientation}; margin: ${props.margin}; }`}</style>
            {toolbar ? (
                <nav
                    aria-label={toolbar.label}
                    className="border-b border-box-border bg-surface px-4 py-3 print:hidden"
                >
                    <SplitRow>
                        <Link href={toolbar.backHref}>{toolbar.backLabel}</Link>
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
            ) : null}
            <div
                className="n26-print-sheet n26-print-sheet-scroll"
                data-page={props.page}
                data-orientation={orientation}
                style={{ "--print-margin": props.margin } as CSSProperties}
            >
                {props.header ? (
                    <Card
                        title={props.header.title}
                        subtitle={props.header.subtitle}
                        badge={props.header.badge}
                    >
                        <ValueColumns columns={props.header.columns} />
                    </Card>
                ) : null}
                {props.campaign ? (
                    <Card title={props.campaign.title}>
                        <GroupColumns columns={props.campaign.columns} />
                    </Card>
                ) : null}
                {props.notes ? (
                    <Card title="Notes">
                        <RichText content={props.notes} className="" />
                    </Card>
                ) : null}
                {props.stash ? (
                    <Card title="Stash" badge={props.stash.badge}>
                        <table className="n26-print-table">
                            <thead>
                                <tr>
                                    <th>Item</th>
                                    <th>Kind</th>
                                    <th
                                        className="is-centered"
                                        style={{ width: "18%" }}
                                    >
                                        Rating
                                    </th>
                                </tr>
                            </thead>
                            <tbody>
                                {props.stash.rows.map((row, index) => (
                                    <tr key={index}>
                                        <td>{row.name}</td>
                                        <td>{row.kind}</td>
                                        <td className="is-centered">
                                            {row.rating}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </Card>
                ) : null}
                <div
                    className="n26-print-grid"
                    data-print-cols={props.gridColumns}
                    style={
                        {
                            "--print-cols": String(props.gridColumns),
                            "--print-gutter": "4mm",
                        } as CSSProperties
                    }
                >
                    {props.models.map((model, index) => (
                        <ModelCard key={index} model={model} />
                    ))}
                </div>
            </div>
        </>
    );
}
