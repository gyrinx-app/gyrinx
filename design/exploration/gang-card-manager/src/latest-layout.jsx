// Local comparison: the current gang-page primitives with the retained manager draft.
import React, { useRef } from "react";
import { LayoutFreeform } from "lucide-react";
import {
    PageFrame,
    Card,
    Button,
    Icon,
    SectionHeading,
    Text,
    SectionNav,
    ColorSwatch,
    Breadcrumbs,
    GangFigures,
    ModelPreview,
} from "../../../../n26/frontend/ui/index";
import { ModelCardTabs } from "../../../../n26/frontend/islands/gang-sheet/ModelCardTabs";
import { GroupBoxes } from "./group-boxes.jsx";
import * as M from "./card-manager-model.js";
import { physical, mental, profiles, archetypes } from "./gang-sheet-data.js";

const stat = (shortName, value, firstOfGroup = false) => ({
    shortName,
    fullName: shortName,
    value,
    highlighted: false,
    firstOfGroup,
    explanation: "",
});
const line = (text) => ({ text, explanation: "", choices: [] });
function display(node, pet, index, owner) {
    const model = pet
        ? { name: pet, type: pet, rating: 0, gear: "Claws and teeth", rank: 5 }
        : M.models[node.id];
    const profile = pet ? null : profiles[node.id];
    return {
        name: model.name,
        rating: model.rating,
        profileName: model.type,
        ownerLine: pet ? `Attached to ${owner}` : "",
        typeLine: pet
            ? "Fighter (Beast, Pet)"
            : `Fighter (${archetypes[model.rank]})`,
        xp: Number(profile?.xp.split("/")[0] || 0),
        xpTarget: profile?.xp.split("/")[1] || "—",
        typeSpan: 4,
        statGroups: [
            physical.map((name, i) =>
                stat(
                    name,
                    (profile?.stats || [
                        "5″",
                        "4+",
                        "4+",
                        "3",
                        "3",
                        "1",
                        "3+",
                        "1",
                        "6+",
                    ])[i],
                    i === 0,
                ),
            ),
            mental.map((name, i) =>
                stat(
                    name,
                    (profile?.mind || ["7+", "6+", "7+", "7+"])[i],
                    i === 0,
                ),
            ),
        ],
        details: [
            {
                label: "Skills",
                parts: [
                    { kind: "names", lines: [line(profile?.skills || "—")] },
                ],
            },
            {
                label: "Gear",
                parts: [
                    {
                        kind: "gear",
                        lines: [
                            line(
                                (model.pets || []).join(", ") || "Flak armour",
                            ),
                        ],
                    },
                ],
            },
        ],
        weaponColumns: ["SR", "LR", "Str", "AP", "L"].map((name) =>
            stat(name, ""),
        ),
        weapons: model.gear.split(" · ").map((name) => ({
            name,
            stats: ["E", "—", "S", "—", "1"].map((value, i) =>
                stat(["SR", "LR", "Str", "AP", "L"][i], value),
            ),
            traits: [],
            accessories: [],
            choices: [],
            profiles: [],
        })),
    };
}
function Member({ node, pet, index, owner, hidden }) {
    const card = display(node, pet, index, owner),
        model = M.models[node.id],
        id = pet ? `${node.id}-pet-${index}` : node.id;
    const prose = { written: false, content: [], editHref: "" };
    return (
        <div
            className="latest-model-card"
            data-flip={`card-${id}`}
            data-card-id={id}
            hidden={hidden}
        >
            <ModelPreview
                {...card}
                presentation={{
                    id: `model-${id}`,
                    label: card.name,
                    renameAction: null,
                    ownerAction: null,
                    profileExtra: model.status ? (
                        <Text as="span" variant="caption">
                            {model.status}
                        </Text>
                    ) : null,
                    figures: undefined,
                    actions: null,
                    dead: !!model.status,
                }}
            >
                <ModelCardTabs card={card} lore={prose} notes={prose} />
            </ModelPreview>
        </div>
    );
}
function Panel({ node, hidden }) {
    const name = M.models[node.id].name;
    return (
        <section
            hidden={hidden}
            className="latest-gang-panel"
            id={
                node.id === "stash"
                    ? "roster-stash"
                    : node.id === "actions"
                      ? "roster-activities"
                      : "n26-campaign-state"
            }
            data-flip={`card-${node.id}`}
        >
            <Card header={<SectionHeading level={2}>{name}</SectionHeading>}>
                {node.id === "campaign" ? (
                    <dl className="latest-panel-facts">
                        {[
                            ["Campaign", "Dustfall Dominion"],
                            ["Faction", "Violet"],
                            ["Reputation", "3"],
                            ["Income", "60¢"],
                            ["Territories", "Settlement · Chem-pit"],
                        ].map(([label, value]) => (
                            <div key={label}>
                                <dt>{label}</dt>
                                <dd>{value}</dd>
                            </div>
                        ))}
                    </dl>
                ) : node.id === "stash" ? (
                    <>
                        <Text variant="body">120¢ · Equipment 55¢</Text>
                        <dl className="latest-panel-facts">
                            {[
                                ["Lasgun", "1 × 15¢"],
                                ["Stiletto knife", "2 × 10¢"],
                                ["Flak armour", "1 × 20¢"],
                            ].map(([label, value]) => (
                                <div key={label}>
                                    <dt>{label}</dt>
                                    <dd>{value}</dd>
                                </div>
                            ))}
                        </dl>
                    </>
                ) : (
                    <div className="flex flex-col gap-2">
                        <Text variant="body">Hire models</Text>
                        <Text variant="body">Visit the trading post</Text>
                        <Text variant="body">Record a battle</Text>
                    </div>
                )}
            </Card>
        </section>
    );
}
export function GangSheet({
    saved,
    page,
    trigger,
    onOpen,
    onToggleTheme,
    notice,
    onEditGroup,
}) {
    const roster = useRef();
    const cards = M.flatten(saved),
        members = cards.filter((n) => !M.models[n.id].special),
        panels = cards.filter((n) => M.models[n.id].special);
    const rating = members.reduce((sum, n) => sum + M.models[n.id].rating, 0),
        count = members.reduce(
            (sum, n) => sum + 1 + (M.models[n.id].pets?.length || 0),
            0,
        );
    const figures = {
        items: [
            ["TP", "Trade points", "—"],
            ["R", "Rating", `${rating}¢`],
            ["Cr", "Credits", "120¢"],
            ["Eq", "Equipment", "55¢"],
            ["W", "Wealth", `${rating + 175}¢`],
        ].map(([short, label, value]) => ({
            short,
            label,
            value,
            absent: "",
            href: "",
        })),
        roster: {
            count,
            rating,
            groups: members.map((n) => ({
                profile: M.models[n.id].type,
                category: archetypes[M.models[n.id].rank],
                count: 1,
            })),
            models: members.map((n) => ({
                name: M.models[n.id].name,
                rating: M.models[n.id].rating,
            })),
        },
    };
    return (
        <>
            <header
                className="n26-site-nav @container/site dark sticky top-0 z-40 w-full border-b border-ink-800"
                aria-label="Gyrinx"
            >
                <div className="n26-nav-bar flex h-14 items-center gap-2 px-4">
                    <a
                        href="/gang/"
                        className="n26-site-brand flex items-center gap-2"
                    >
                        <img
                            src="https://gyrinx.app/static/platform/img/brand/logo-gold-transparent-bg.688efa78e2c1.svg"
                            width="24"
                            height="24"
                            alt=""
                        />
                        Gyrinx
                    </a>
                    <span className="truncate text-sm text-ink-400">
                        The Nightshade Coven
                    </span>
                    <div className="ml-auto flex items-center gap-2">
                        <Text as="span" variant="caption">
                            Local preview
                        </Text>
                        <Button
                            aria-label="Toggle dark mode"
                            title="Toggle dark mode"
                            onClick={onToggleTheme}
                            variant="ghost"
                            size="sm"
                        >
                            <Icon name="sun" />
                        </Button>
                    </div>
                </div>
            </header>
            <main id="content" className="latest-site-content">
                <PageFrame
                    className="n26-section-page n26-gang-sheet @container/sheet flex flex-col gap-4"
                    title={
                        <>
                            <ColorSwatch color="purple" />
                            The Nightshade Coven
                        </>
                    }
                    lead="Escher"
                    breadcrumb={
                        <Breadcrumbs
                            items={[
                                { label: "Demo owner" },
                                { label: "The Nightshade Coven" },
                            ]}
                        />
                    }
                    actions={<GangFigures data={figures} />}
                >
                    <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                            <Button
                                size="sm"
                                variant="default"
                                onClick={() =>
                                    document
                                        .getElementById("gang-details")
                                        ?.scrollIntoView()
                                }
                            >
                                Gang details
                            </Button>
                            <Button
                                size="sm"
                                variant="default"
                                ref={trigger}
                                onClick={onOpen}
                            >
                                <LayoutFreeform
                                    size={16}
                                    strokeWidth={1.7}
                                    aria-hidden="true"
                                />
                                Card Manager
                            </Button>
                        </div>
                        <Button size="sm" variant="primary" disabled>
                            Hire fighters
                        </Button>
                    </div>
                    {notice && (
                        <div role="status">
                            <Text variant="small">{notice}</Text>
                        </div>
                    )}
                    <SectionNav
                        label="Gang sections"
                        items={[
                            { id: "roster", label: "Roster" },
                            { id: "gang-details", label: "Info" },
                            { id: "roster-stash", label: "Stash" },
                            { id: "roster-activities", label: "Actions" },
                            { id: "n26-campaign-state", label: "Campaign" },
                        ]}
                    />
                    <div className="n26-sheet-layout" ref={page}>
                        <section
                            id="roster"
                            className="min-w-0"
                            aria-label="Roster"
                        >
                            <div className="latest-roster-wrap">
                                <div className="n26-roster-grid" ref={roster}>
                                    {members.flatMap((n) => [
                                        <Member
                                            key={n.id}
                                            node={n}
                                            hidden={M.isHidden(saved, n.id)}
                                        />,
                                        ...(M.models[n.id].pets || []).map(
                                            (pet, index) => (
                                                <Member
                                                    key={`${n.id}-pet-${index}`}
                                                    node={n}
                                                    pet={pet}
                                                    index={index}
                                                    hidden={M.isHidden(
                                                        saved,
                                                        n.id,
                                                    )}
                                                    owner={M.models[n.id].name}
                                                />
                                            ),
                                        ),
                                    ])}
                                </div>
                                <GroupBoxes
                                    grid={roster}
                                    saved={saved}
                                    onEditGroup={onEditGroup}
                                />
                            </div>
                        </section>
                        <aside
                            id="gang-management"
                            className="n26-sheet-management"
                            aria-label="Gang management"
                        >
                            <section id="gang-details">
                                <Card
                                    header={
                                        <SectionHeading level={2}>
                                            Gang information
                                        </SectionHeading>
                                    }
                                >
                                    <dl className="latest-panel-facts">
                                        <div>
                                            <dt>Gang traits</dt>
                                            <dd>Law abiding, Chem-alchemy</dd>
                                        </div>
                                        <div>
                                            <dt>Skill trees</dt>
                                            <dd>
                                                Agility · Combat · Finesse ·
                                                Shooting
                                            </dd>
                                        </div>
                                    </dl>
                                </Card>
                            </section>
                            {panels.map((node) => (
                                <Panel
                                    key={node.id}
                                    node={node}
                                    hidden={M.isHidden(saved, node.id)}
                                />
                            ))}
                        </aside>
                    </div>
                    <Text variant="caption">
                        Local design preview using current Gyrinx components.
                        Models reorder in the roster; gang panels reorder in the
                        sidebar. Refund, archive and delete are simulated.
                    </Text>
                </PageFrame>
            </main>
        </>
    );
}
