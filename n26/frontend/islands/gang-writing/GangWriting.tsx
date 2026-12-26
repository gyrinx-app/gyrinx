import type { ComponentProps } from "react";
import {
    Breadcrumbs,
    ColorSwatch,
    FlairName,
    GangFigures,
    Link,
    PageFrame,
    RichText,
    SectionHeading,
    Text,
    UserLink,
    type GangFiguresData,
    type RichTextNode,
    type SvgNode,
} from "../../ui";

type Entry = {
    name: string;
    profile: string;
    imageUrl: string;
    imageAlt: string;
    prose: RichTextNode[];
    editUrl: string;
};

export type GangWritingProps = {
    kind: "lore" | "notes";
    title: string;
    pageLabel: string;
    colour: string;
    owner: ComponentProps<typeof UserLink> | null;
    gangHref: string;
    gangType: { name: string; artwork: SvgNode | null };
    figures: GangFiguresData;
    imageUrl: string;
    imageAlt: string;
    prose: RichTextNode[];
    editUrl: string;
    showEdit: boolean;
    gap: string;
    gapLink: string;
    editAction: string;
    empty: string;
    entries: Entry[];
};

function EditLink({ href, label }: { href: string; label: string }) {
    return (
        <Text
            as="div"
            variant="small"
            className="n26-action-links mt-2 flex flex-wrap items-center"
        >
            <Link href={href} tone="muted">
                {label}
            </Link>
        </Text>
    );
}

function Picture({
    src,
    alt,
    wide,
}: {
    src: string;
    alt: string;
    wide?: boolean;
}) {
    if (!src) return null;
    return (
        <img
            src={src}
            alt={alt}
            className={
                wide
                    ? "float-start mb-3 me-6 w-full max-w-md rounded-box"
                    : "float-start mb-3 me-6 w-40 rounded-box sm:w-48"
            }
        />
    );
}

export function GangWriting(props: GangWritingProps) {
    return (
        <PageFrame
            title={
                <>
                    {props.colour ? <ColorSwatch color={props.colour} /> : null}
                    {props.title}
                </>
            }
            lead={
                <FlairName
                    name={props.gangType.name}
                    artwork={props.gangType.artwork}
                    tone="ink"
                />
            }
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...(props.owner
                            ? [{ label: <UserLink {...props.owner} /> }]
                            : []),
                        { label: props.title, href: props.gangHref },
                        { label: props.pageLabel },
                    ]}
                />
            }
            actions={<GangFigures data={props.figures} />}
        >
            <div className="flow-root">
                <Picture src={props.imageUrl} alt={props.imageAlt} wide />
                {props.prose.length > 0 ? (
                    <RichText content={props.prose} className="rich-text" />
                ) : (
                    props.gap && (
                        <Text variant="muted">
                            {props.gap}
                            <Link href={props.editUrl}>{props.gapLink}</Link>.
                        </Text>
                    )
                )}
                {props.showEdit && (
                    <EditLink href={props.editUrl} label={props.editAction} />
                )}
            </div>
            {props.entries.map((entry, index) => (
                <section
                    key={`${entry.name}-${index}`}
                    className="flow-root border-t border-box-border pt-6"
                    data-lore-entry={
                        props.kind === "lore" ? entry.name : undefined
                    }
                    data-notes-entry={
                        props.kind === "notes" ? entry.name : undefined
                    }
                >
                    <Picture src={entry.imageUrl} alt={entry.imageAlt} />
                    <div className="flex flex-wrap items-baseline">
                        <SectionHeading level={2} variant="prominent">
                            {entry.name}
                        </SectionHeading>
                        {entry.profile && (
                            <Text as="span" variant="muted" className="ms-1">
                                {entry.profile}
                            </Text>
                        )}
                    </div>
                    {entry.prose.length > 0 && (
                        <RichText
                            content={entry.prose}
                            className="rich-text mt-2"
                        />
                    )}
                    {entry.editUrl && (
                        <EditLink
                            href={entry.editUrl}
                            label={props.editAction}
                        />
                    )}
                </section>
            ))}
            {props.empty && <Text variant="muted">{props.empty}</Text>}
        </PageFrame>
    );
}
