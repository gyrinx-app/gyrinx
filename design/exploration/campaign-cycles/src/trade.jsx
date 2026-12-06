import cotton from "./cotton.json";
import { gangIcons } from "./campaign-fixtures.js";
import React, { useState } from "react";
import {
    Handshake,
    LockKeyhole,
    Check,
    Package,
    Coins,
    Landmark,
    ArrowRightLeft,
    Plus,
    Undo2,
} from "lucide-react";
import { Button, Icon } from "./controls.jsx";
import { Select, Input } from "./surface-controls.jsx";
import { TextArea, Tag, CheckField } from "./campaign-ui.jsx";
import { CampaignCard as Card } from "./campaign-view.jsx";
import { Cotton } from "./campaign-cotton.jsx";
import * as T from "./trade-model.js";
export function GangIdentity({
    gang,
    offer = false,
    compact = false,
    showOwner = true,
}) {
    return (
        <div
            className="tr-gang"
            style={{ "--tr-colour": `var(--color-${gang.colour}-500)` }}
        >
            <span className="tr-gang-icon">
                <img
                    src={
                        gang.iconUrl ||
                        `/static/history/${gangIcons[gang.id] || "custom-gang"}.svg`
                    }
                    alt=""
                />
            </span>
            <div>
                {compact ? (
                    <strong className="tr-identity-name">{gang.name}</strong>
                ) : (
                    <h2>
                        {gang.name}
                        {offer ? "’s offer" : ""}
                    </h2>
                )}
                {showOwner && <p>{gang.owner}</p>}
            </div>
        </div>
    );
}
function OfferEditor({
    state,
    gang,
    offer,
    setOffer,
    trade,
    fixedTerms,
    creditsLocked,
}) {
    const holdings = T.availableHoldings(state, gang.id, trade);
    return (
        <div className="tr-editor">
            <Input
                label={fixedTerms ? "Credits offered" : "Credits"}
                type={creditsLocked ? "text" : "number"}
                min="0"
                max={T.availableCredits(state, gang.id, trade)}
                required
                disabled={creditsLocked}
                value={
                    creditsLocked
                        ? "Clear credits requested to offer credits."
                        : offer.credits
                }
                onChange={(v) =>
                    setOffer({ ...offer, credits: v === "" ? "" : Number(v) })
                }
                onBlur={() => {
                    if (fixedTerms && offer.credits === "")
                        setOffer({ ...offer, credits: 0 });
                }}
            />
            {!creditsLocked && (
                <p className="cp-help">
                    {T.availableCredits(state, gang.id, trade)}¢ available
                </p>
            )}
            <p className="cp-help">
                Only equipment in the gang’s stash can be offered.
            </p>
            {["Equipment", "Assets / resources"].map((kind) => (
                <fieldset key={kind}>
                    <legend>
                        <Icon
                            icon={kind === "Equipment" ? Package : Landmark}
                            size={16}
                        />
                        {kind}
                    </legend>
                    {holdings
                        .filter((h) => h.kind === kind)
                        .map((h) => (
                            <CheckField
                                key={h.id}
                                label={h.name}
                                checked={offer.holdings.includes(h.id)}
                                onChange={(checked) =>
                                    setOffer({
                                        ...offer,
                                        holdings: checked
                                            ? [...offer.holdings, h.id]
                                            : offer.holdings.filter(
                                                  (id) => id !== h.id,
                                              ),
                                    })
                                }
                            />
                        ))}
                    {!holdings.some((h) => h.kind === kind) && (
                        <p className="cp-help">No available holdings.</p>
                    )}
                </fieldset>
            ))}
            {!fixedTerms && (
                <TextArea
                    label="Offer note (optional)"
                    value={offer.note || ""}
                    onChange={(note) => setOffer({ ...offer, note })}
                    maxLength={4000}
                    help="Part of this offer. Both gangs accept these terms, including any IOU or other agreement."
                />
            )}
        </div>
    );
}
function OfferSummary({ state, offer }) {
    return (
        <div className="tr-summary">
            <div className="tr-holding">
                <Icon icon={Coins} />
                <span>Credits</span>
                <strong>{offer.credits}¢</strong>
            </div>
            {["Equipment", "Assets / resources"].map((kind) => (
                <section key={kind}>
                    <h3>
                        <Icon
                            icon={kind === "Equipment" ? Package : Landmark}
                            size={16}
                        />
                        {kind}
                    </h3>
                    {offer.holdings
                        .map((id) =>
                            state.tradeHoldings.find((h) => h.id === id),
                        )
                        .filter((h) => h?.kind === kind)
                        .map((h) => (
                            <div className="tr-holding" key={h.id}>
                                <span>{h.name}</span>
                                <span>× 1</span>
                            </div>
                        ))}
                    {!offer.holdings.some(
                        (id) =>
                            state.tradeHoldings.find((h) => h.id === id)
                                ?.kind === kind,
                    ) && <p className="cp-help">None offered</p>}
                </section>
            ))}
            <section>
                <h3>Offer note</h3>
                <p className="tr-note-text">
                    {offer.note || "No additional terms."}
                </p>
            </section>
        </div>
    );
}
export function TradeSettings({ state, arbitrator, commit }) {
    const [enabled, setEnabled] = useState(!!state.tradingEnabled);
    if (!arbitrator)
        return <p>Only the campaign arbitrator can edit these settings.</p>;
    return (
        <Card title="Campaign trading">
            <form
                className="tr-settings"
                onSubmit={(e) => {
                    e.preventDefault();
                    commit((s) => {
                        s.tradingEnabled = enabled;
                    }, "Campaign trading settings saved.");
                }}
            >
                <CheckField
                    label="Allow trades between campaign gangs"
                    checked={enabled}
                    onChange={setEnabled}
                />
                <p className="cp-help">
                    Disabled by default. When disabled, existing trades remain
                    available as records. Participants can decline direct trades
                    or cancel listings they posted.
                </p>
                <Button variant="success" type="submit">
                    Save
                </Button>
            </form>
        </Card>
    );
}
export function TradeList({
    state,
    actor,
    open,
    listingHref,
    create,
    createOpen,
}) {
    const canPost =
        state.tradingEnabled && state.gangs.some((g) => g.owner === actor);
    const listings = state.gangs.some((g) => g.owner === actor)
        ? state.trades.filter((t) => t.requested && t.status === "open")
        : [];
    const trades = state.trades.filter(
        (t) =>
            !(t.requested && t.status === "open") &&
            [t.from, t.to].some(
                (id) => state.gangs.find((g) => g.id === id)?.owner === actor,
            ),
    );
    return (
        <div className="tr-workspace">
            <Card
                title="Your trades"
                action={
                    <Button
                        icon={Plus}
                        variant="primary"
                        disabled={!canPost}
                        onClick={create}
                    >
                        Start a trade
                    </Button>
                }
            >
                <div className="tr-list">
                    {!trades.length && (
                        <p className="cp-help">
                            No trades yet. Start a trade with another gang in
                            this campaign.
                        </p>
                    )}
                    {trades.map((t) => (
                        <button key={t.id} onClick={() => open(t.id)}>
                            <Icon icon={Handshake} />
                            <span>
                                {state.gangs.find((g) => g.id === t.from)?.name}{" "}
                                {t.to ? (
                                    <>
                                        <span className="text-muted">with</span>{" "}
                                        {
                                            state.gangs.find(
                                                (g) => g.id === t.to,
                                            )?.name
                                        }
                                    </>
                                ) : (
                                    <span className="text-muted">
                                        open trade
                                    </span>
                                )}
                            </span>
                            <Tag>{T.statusLabel(t.status)}</Tag>
                        </button>
                    ))}
                </div>
            </Card>
            <Card
                title="Open trades"
                action={
                    <Button
                        icon={Plus}
                        variant="primary"
                        disabled={!canPost}
                        onClick={createOpen}
                    >
                        Post an open trade
                    </Button>
                }
            >
                {listings.length ? (
                    <Cotton
                        name="table"
                        slots={{
                            content: (
                                <>
                                    <thead>
                                        <tr>
                                            <th scope="col">Gang</th>
                                            <th scope="col">Owner</th>
                                            <th scope="col">Offers</th>
                                            <th scope="col">Wants</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {listings.map((trade) => {
                                            const maker = state.gangs.find(
                                                (g) => g.id === trade.from,
                                            );
                                            return (
                                                <tr
                                                    key={trade.id}
                                                    className="relative"
                                                >
                                                    <td className="tr-table-gang">
                                                        <a
                                                            className="n26-row-link focus-ring block"
                                                            href={listingHref(
                                                                trade.id,
                                                            )}
                                                            aria-label={`View open trade from ${maker.name}`}
                                                        >
                                                            <GangIdentity
                                                                gang={maker}
                                                                compact
                                                                showOwner={
                                                                    false
                                                                }
                                                            />
                                                        </a>
                                                    </td>
                                                    <td>{maker.owner}</td>
                                                    <td>
                                                        {termsLabel(
                                                            T.offerSnapshot(
                                                                state,
                                                                trade.from,
                                                                trade.offers[
                                                                    trade.from
                                                                ],
                                                            ),
                                                        )}
                                                    </td>
                                                    <td>
                                                        {termsLabel(
                                                            trade.requested,
                                                        )}
                                                    </td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </>
                            ),
                        }}
                    />
                ) : (
                    <p className="cp-help">No open trades posted yet.</p>
                )}
            </Card>
        </div>
    );
}

function termsLabel({ credits, holdings }) {
    return [
        ...(credits ? [`${credits}¢`] : []),
        ...holdings.map((item) =>
            item.quantity > 1 ? `${item.name} × ${item.quantity}` : item.name,
        ),
    ].join(", ");
}

function Terms({ terms }) {
    return (
        <ul className="tr-terms">
            {terms.credits > 0 && <li>{terms.credits}¢</li>}
            {terms.holdings.map((item) => (
                <li key={item.id || JSON.stringify([item.kind, item.name])}>
                    {item.name}
                    {item.quantity > 1 && ` × ${item.quantity}`}
                    <span className="cp-help">{item.kind}</span>
                </li>
            ))}
        </ul>
    );
}

function RequestEditor({ state, requested, setRequested, creditsLocked }) {
    return (
        <div className="tr-editor">
            <Input
                label="Credits requested"
                type={creditsLocked ? "text" : "number"}
                min="0"
                disabled={creditsLocked}
                value={
                    creditsLocked
                        ? "Clear credits offered to request credits."
                        : requested.credits
                }
                onChange={(credits) =>
                    setRequested({
                        ...requested,
                        credits: credits === "" ? "" : Number(credits),
                    })
                }
                onBlur={() => {
                    if (requested.credits === "")
                        setRequested({ ...requested, credits: 0 });
                }}
            />
            <fieldset>
                <legend>Gear requested</legend>
                {T.requestableGear(state).map((item) => {
                    const matches = (h) =>
                        h.name === item.name && h.kind === item.kind;
                    const selected = requested.holdings.find(matches);
                    const setQuantity = (quantity) => {
                        let holdings = requested.holdings;
                        if (quantity === null)
                            holdings = holdings.filter((h) => !matches(h));
                        else if (selected)
                            holdings = holdings.map((h) =>
                                matches(h) ? { ...h, quantity } : h,
                            );
                        else holdings = [...holdings, { ...item, quantity }];
                        setRequested({ ...requested, holdings });
                    };
                    return (
                        <div
                            className="tr-request-item"
                            key={JSON.stringify([item.kind, item.name])}
                        >
                            <CheckField
                                label={item.name}
                                checked={!!selected}
                                onChange={(checked) =>
                                    setQuantity(checked ? 1 : null)
                                }
                            />
                            {selected && (
                                <Input
                                    label={`Quantity of ${item.name}`}
                                    type="number"
                                    min="1"
                                    value={selected.quantity}
                                    onChange={(quantity) =>
                                        setQuantity(
                                            quantity === ""
                                                ? ""
                                                : Number(quantity),
                                        )
                                    }
                                />
                            )}
                        </div>
                    );
                })}
            </fieldset>
        </div>
    );
}

function OpenTradeScreen({ state, actor, trade, commit, open }) {
    const gangs = state.gangs.filter((g) => g.owner === actor);
    const maker = state.gangs.find((g) => g.id === trade?.from);
    const own = maker?.owner === actor;
    const [gangId, setGang] = useState(gangs[0]?.id || "");
    const [offer, setOffer] = useState(T.emptyOffer);
    const [requested, setRequested] = useState(() => ({
        credits: 0,
        holdings: [],
    }));
    const [editingRevision, setEditingRevision] = useState(null);
    const editing = trade?.status === "open" && editingRevision !== null;
    const editingTerms = !trade || editing;
    const selected = gangs.find((g) => g.id === gangId);
    const offeringGang = editing ? maker : selected;
    const cancelled = trade?.status === "cancelled";
    const accepting = trade && !own && !cancelled;
    const revision = trade?.revision ?? 0;
    const issue =
        trade && !cancelled
            ? T.openTradeIssue(trade.offers[trade.from], trade.requested)
            : "";
    const payment =
        accepting &&
        !issue &&
        selected &&
        T.matchingOffer(state, gangId, trade.requested);
    if (!gangs.length)
        return (
            <p role="alert">
                You need a gang in this campaign to view open trades.
            </p>
        );
    const act = (action, data, message) =>
        commit((s) => T.actOnTrade(s, trade.id, actor, action, data), message);
    function beginEdit() {
        setOffer(structuredClone(trade.offers[trade.from]));
        setRequested({
            credits: trade.requested.credits,
            holdings: trade.requested.holdings.filter(
                (item) => item.kind === "Equipment",
            ),
        });
        setEditingRevision(revision);
    }
    const gangSelect = (
        <Select
            label="Your gang"
            value={gangId}
            onChange={(id) => {
                setGang(id);
                if (!trade) setOffer(T.emptyOffer());
            }}
            options={gangs.map((g) => [g.id, g.name])}
        />
    );
    return (
        <div className="tr-workspace">
            <div className="tr-heading">
                <div className="cp-inline">
                    <Icon icon={Handshake} size={24} />
                    <h1>
                        {editing
                            ? "Edit open trade"
                            : trade
                              ? "Open trade"
                              : "Post an open trade"}
                    </h1>
                    {trade && <Tag>{T.statusLabel(trade.status)}</Tag>}
                </div>
                <p>
                    {cancelled
                        ? "The reserved credits and holdings are available again."
                        : accepting
                          ? "Accept the posted terms to complete the exchange immediately."
                          : trade
                            ? "Your current offer stays reserved until someone accepts, you save changes, or you cancel the listing."
                            : "Your offer is reserved when you post. The exchange completes when another player provides everything you ask for."}
                </p>
            </div>
            {!state.tradingEnabled && !cancelled && (
                <p role="status" className="cp-help">
                    Trading is disabled for this campaign.
                </p>
            )}
            {issue && (
                <p className="cp-help">
                    {issue} The posting gang can edit or cancel this trade.
                </p>
            )}
            {(!trade || accepting) && (
                <Card title={trade ? "Accepting gang" : "Posting gang"}>
                    <div className="tr-editor">
                        {gangSelect}
                        {trade && !payment && !issue && (
                            <p className="cp-help">
                                This gang does not have all the requested
                                credits and holdings available.
                            </p>
                        )}
                    </div>
                </Card>
            )}
            <div className="tr-offers">
                <section className="tr-offer tr-listing-terms">
                    <header>
                        <h2>
                            {editingTerms
                                ? "You give"
                                : accepting
                                  ? "You receive"
                                  : "Offered"}
                        </h2>
                        {maker && <GangIdentity gang={maker} compact />}
                    </header>
                    {editingTerms ? (
                        offeringGang && (
                            <OfferEditor
                                state={state}
                                gang={offeringGang}
                                offer={offer}
                                setOffer={setOffer}
                                trade={trade?.id}
                                fixedTerms
                                creditsLocked={
                                    requested.credits > 0 &&
                                    !(offer.credits > 0)
                                }
                            />
                        )
                    ) : (
                        <Terms
                            terms={T.offerSnapshot(
                                state,
                                maker.id,
                                trade.offers[maker.id],
                            )}
                        />
                    )}
                </section>
                <section className="tr-offer tr-listing-terms">
                    <header>
                        <h2>
                            {accepting
                                ? "You give"
                                : !editingTerms
                                  ? "Requested"
                                  : "You receive"}
                        </h2>
                    </header>
                    {editingTerms ? (
                        <RequestEditor
                            state={state}
                            requested={requested}
                            setRequested={setRequested}
                            creditsLocked={
                                offer.credits > 0 && !(requested.credits > 0)
                            }
                        />
                    ) : (
                        <Terms terms={trade.requested} />
                    )}
                </section>
            </div>
            {!cancelled && (
                <div className="cp-inline">
                    {trade ? (
                        own && editing ? (
                            <>
                                <Button
                                    variant="default"
                                    onClick={() => setEditingRevision(null)}
                                >
                                    Discard changes
                                </Button>
                                <Button
                                    variant="success"
                                    disabled={!state.tradingEnabled}
                                    onClick={async () => {
                                        if (
                                            await act(
                                                "edit-open",
                                                {
                                                    offer,
                                                    requested,
                                                    revision: editingRevision,
                                                },
                                                "Open trade updated.",
                                            )
                                        ) {
                                            setEditingRevision(null);
                                        }
                                    }}
                                >
                                    Save offer
                                </Button>
                            </>
                        ) : own ? (
                            <>
                                <Button
                                    variant="primary"
                                    disabled={!state.tradingEnabled}
                                    onClick={beginEdit}
                                >
                                    Edit offer
                                </Button>
                                <Button
                                    variant="default"
                                    onClick={() =>
                                        act(
                                            "cancel-open",
                                            null,
                                            "Open trade cancelled. Your offer is available again.",
                                        )
                                    }
                                >
                                    Cancel listing
                                </Button>
                            </>
                        ) : (
                            <Button
                                variant="success"
                                icon={Check}
                                disabled={!payment || !state.tradingEnabled}
                                onClick={() =>
                                    act(
                                        "accept-open",
                                        { gangId, offer: payment, revision },
                                        "Trade completed.",
                                    )
                                }
                            >
                                Accept trade
                            </Button>
                        )
                    ) : (
                        <Button
                            variant="success"
                            disabled={!selected || !state.tradingEnabled}
                            onClick={async () => {
                                let id;
                                if (
                                    await commit((s) => {
                                        id = T.publishOpenTrade(
                                            s,
                                            actor,
                                            gangId,
                                            offer,
                                            requested,
                                        );
                                    }, "Open trade posted. Your offer is reserved.")
                                )
                                    open(id);
                            }}
                        >
                            Post trade
                        </Button>
                    )}
                </div>
            )}
            {trade && <TradeHistory trade={trade} />}
        </div>
    );
}

export function TradeScreen({ tradeId, ...props }) {
    const trade = props.state.trades.find((t) => t.id === tradeId);
    if (tradeId === "new-open" || (trade?.requested && !trade.to))
        return <OpenTradeScreen {...props} trade={trade} />;
    if (tradeId && !trade)
        return (
            <p role="alert">
                This trade could not be found. Open a trade from the campaign
                log.
            </p>
        );
    return <DirectTradeScreen {...props} trade={trade} />;
}

function DirectTradeScreen({ state, actor, trade, commit, open }) {
    const [from, setFrom] = useState(
        state.gangs.find((g) => g.owner === actor)?.id || "",
    );
    const [to, setTo] = useState(
        state.gangs.find((g) => g.owner !== actor)?.id || "",
    );
    const [offer, setOffer] = useState(T.emptyOffer),
        [editing, setEditing] = useState(false);
    const own =
        trade &&
        [trade.from, trade.to].find(
            (id) => state.gangs.find((g) => g.id === id)?.owner === actor,
        );
    const ended = trade && trade.status !== "open",
        locked = !!trade?.accepted.length;
    const gang = (id) => state.gangs.find((g) => g.id === id);
    const act = (action, data, message) =>
        commit((s) => T.actOnTrade(s, trade.id, actor, action, data), message);
    return (
        <div className="tr-workspace">
            <div className="tr-heading">
                <div className="cp-inline">
                    <Icon icon={Handshake} size={24} />
                    <h1>
                        {trade?.requested
                            ? "Open trade"
                            : trade
                              ? "Gang trade"
                              : "New trade"}
                    </h1>
                    <Tag>{trade ? T.statusLabel(trade.status) : "Draft"}</Tag>
                </div>
                {trade ? (
                    <p className="tr-dates">
                        Opened <TradeTime at={trade.openedAt} />
                        {trade.closedAt ? (
                            <>
                                {" "}
                                · Closed <TradeTime at={trade.closedAt} />
                            </>
                        ) : (
                            " · Still open"
                        )}
                        {trade.undoneAt && (
                            <>
                                {" "}
                                · Undone <TradeTime at={trade.undoneAt} />
                            </>
                        )}
                    </p>
                ) : (
                    <p>Agree an exchange with another gang in this campaign.</p>
                )}
            </div>
            {!trade && (
                <Card title="Participants">
                    <div className="tr-participants">
                        <Select
                            label="Your gang"
                            value={from}
                            onChange={(id) => {
                                setFrom(id);
                                setOffer(T.emptyOffer());
                            }}
                            options={state.gangs
                                .filter((g) => g.owner === actor)
                                .map((g) => [g.id, g.name])}
                        />
                        <Icon icon={ArrowRightLeft} />
                        <Select
                            label="Trade with"
                            value={to}
                            onChange={setTo}
                            options={state.gangs
                                .filter((g) => g.owner !== actor)
                                .map((g) => [g.id, g.name])}
                        />
                    </div>
                </Card>
            )}
            {trade && (
                <div
                    className={`tr-banner ${trade.status === "completed" ? "tr-completed" : ""}`}
                    role="status"
                >
                    <Icon
                        icon={
                            trade.status === "undone"
                                ? Undo2
                                : ended && trade.status === "completed"
                                  ? Check
                                  : locked
                                    ? LockKeyhole
                                    : Handshake
                        }
                    />
                    <div>
                        <strong>
                            {ended
                                ? trade.status === "completed"
                                    ? "Trade completed"
                                    : trade.status === "undone"
                                      ? "Trade undone"
                                      : "Trade declined"
                                : locked
                                  ? "Both offers are locked"
                                  : "Waiting for agreement"}
                        </strong>
                        <p>
                            {ended
                                ? trade.status === "completed"
                                    ? "All offered credits and holdings have changed owner."
                                    : trade.status === "undone"
                                      ? "All transferred credits and holdings were returned. The original agreement has been undone."
                                      : "No credits or holdings were transferred."
                                : locked
                                  ? trade.accepted.includes(own)
                                      ? "You can cancel your acceptance to edit your offer while the trade remains open."
                                      : "Accept the exchange, decline it, or make a counter-offer. A counter-offer clears the acceptance."
                                  : "Each player can change their own offer. Both players must accept the same exchange."}
                        </p>
                    </div>
                </div>
            )}
            <div className="tr-offers">
                {[trade?.from || from, trade?.to || to].map(
                    (id, index) =>
                        gang(id) && (
                            <section
                                key={id}
                                className={`tr-offer ${trade?.accepted.includes(id) ? "tr-offer-accepted" : ""}`}
                                style={{
                                    "--tr-colour": `var(--color-${gang(id).colour}-500)`,
                                }}
                            >
                                <header>
                                    <GangIdentity gang={gang(id)} offer />
                                    <div className="cp-inline">
                                        {trade?.accepted.includes(id) ? (
                                            <span
                                                className={`${cotton.tradeAcceptedBadge} tr-accepted-label`}
                                            >
                                                <Icon icon={Check} size={14} />
                                                Accepted
                                            </span>
                                        ) : (
                                            <Tag>
                                                {ended
                                                    ? T.statusLabel(
                                                          trade.status,
                                                      )
                                                    : id === own ||
                                                        (!trade && index === 0)
                                                      ? "Your offer"
                                                      : "Awaiting acceptance"}
                                            </Tag>
                                        )}
                                        {locked && !ended && (
                                            <Icon
                                                icon={LockKeyhole}
                                                size={14}
                                            />
                                        )}
                                    </div>
                                </header>
                                {(!trade && index === 0) ||
                                (trade &&
                                    editing &&
                                    own === id &&
                                    !locked &&
                                    !ended) ? (
                                    <OfferEditor
                                        state={state}
                                        gang={gang(id)}
                                        offer={offer}
                                        setOffer={setOffer}
                                        trade={trade?.id}
                                    />
                                ) : (
                                    <OfferSummary
                                        state={state}
                                        offer={
                                            trade?.offers[id] || T.emptyOffer()
                                        }
                                    />
                                )}{" "}
                                {trade?.status !== "open" &&
                                    trade?.notes?.some(
                                        (n) => n.actor === gang(id).owner,
                                    ) && (
                                        <section className="tr-legacy-notes">
                                            <h3>
                                                Earlier notes (outside the
                                                accepted offer)
                                            </h3>
                                            {trade.notes
                                                .filter(
                                                    (n) =>
                                                        n.actor ===
                                                        gang(id).owner,
                                                )
                                                .map((n, i) => (
                                                    <p
                                                        key={i}
                                                        className="tr-note-text"
                                                    >
                                                        {n.text}
                                                    </p>
                                                ))}
                                        </section>
                                    )}
                                {!trade && index === 1 && (
                                    <p className="tr-card-foot cp-help">
                                        {gang(id).owner} adds their offer after
                                        you open the trade.
                                    </p>
                                )}
                                {trade &&
                                    own === id &&
                                    !ended &&
                                    !locked &&
                                    state.tradingEnabled && (
                                        <div className="tr-card-foot">
                                            {editing ? (
                                                <>
                                                    <Button
                                                        variant="default"
                                                        onClick={() =>
                                                            setEditing(false)
                                                        }
                                                    >
                                                        Cancel
                                                    </Button>
                                                    <Button
                                                        variant="success"
                                                        onClick={async () => {
                                                            if (
                                                                await act(
                                                                    "offer",
                                                                    offer,
                                                                    "Offer saved.",
                                                                )
                                                            )
                                                                setEditing(
                                                                    false,
                                                                );
                                                        }}
                                                    >
                                                        Save offer
                                                    </Button>
                                                </>
                                            ) : (
                                                <Button
                                                    variant="primary"
                                                    onClick={() => {
                                                        setOffer(
                                                            structuredClone(
                                                                trade.offers[
                                                                    id
                                                                ],
                                                            ),
                                                        );
                                                        setEditing(true);
                                                    }}
                                                >
                                                    Edit offer
                                                </Button>
                                            )}
                                        </div>
                                    )}
                            </section>
                        ),
                )}
            </div>
            {trade && own && !ended && (
                <div className="tr-actions">
                    <p className="cp-help">
                        {trade.accepted.includes(own)
                            ? "You accepted. Waiting for the other gang."
                            : "Review both offers before accepting."}
                    </p>
                    <div>
                        <Button
                            variant="default"
                            onClick={() =>
                                act("decline", null, "Trade declined.")
                            }
                        >
                            Decline
                        </Button>
                        {locked && !trade.accepted.includes(own) && (
                            <Button
                                variant="primary"
                                disabled={!state.tradingEnabled}
                                onClick={async () => {
                                    if (
                                        await act(
                                            "counter",
                                            null,
                                            "Acceptance cleared. Revise your offer.",
                                        )
                                    ) {
                                        setOffer(
                                            structuredClone(trade.offers[own]),
                                        );
                                        setEditing(true);
                                    }
                                }}
                            >
                                Counter-offer
                            </Button>
                        )}
                        {trade.accepted.includes(own) ? (
                            <Button
                                variant="default"
                                onClick={async () => {
                                    if (
                                        await act(
                                            "withdraw",
                                            null,
                                            "Acceptance cancelled. Revise your offer.",
                                        )
                                    ) {
                                        setOffer(
                                            structuredClone(trade.offers[own]),
                                        );
                                        setEditing(true);
                                    }
                                }}
                            >
                                Cancel acceptance
                            </Button>
                        ) : (
                            <Button
                                variant="success"
                                icon={Check}
                                disabled={editing || !state.tradingEnabled}
                                onClick={() =>
                                    act("accept", null, "Acceptance recorded.")
                                }
                            >
                                Accept
                            </Button>
                        )}
                    </div>
                </div>
            )}
            {trade && !own && (
                <p className="cp-help">
                    Only the owners of these two gangs can interact with the
                    trade.
                </p>
            )}
            {["completed", "undone"].includes(trade?.status) && (
                <Card
                    title={
                        trade.status === "undone"
                            ? "Original exchange (undone)"
                            : "What changed hands"
                    }
                >
                    <div className="tr-transfer-summary">
                        {T.transferSummary(state, trade).map((transfer) => (
                            <section key={transfer.from}>
                                <div className="tr-transfer-route">
                                    <GangIdentity
                                        gang={{
                                            ...gang(transfer.from),
                                            name: transfer.fromName,
                                        }}
                                        compact
                                    />
                                    <span className="cp-help tr-transfer-to">
                                        to
                                    </span>
                                    <GangIdentity
                                        gang={{
                                            ...gang(transfer.to),
                                            name: transfer.toName,
                                        }}
                                        compact
                                    />
                                </div>
                                <ul>
                                    {transfer.credits > 0 && (
                                        <li>{transfer.credits}¢</li>
                                    )}
                                    {transfer.holdings.map((h) => (
                                        <li key={h.id}>{h.name} × 1</li>
                                    ))}
                                </ul>
                                {!transfer.credits &&
                                    !transfer.holdings.length && (
                                        <p className="cp-help">
                                            No credits or holdings transferred.
                                        </p>
                                    )}
                                {transfer.note && (
                                    <div>
                                        <h4>
                                            Agreed note from {transfer.fromName}
                                        </h4>
                                        <p className="tr-note-text">
                                            {transfer.note}
                                        </p>
                                    </div>
                                )}
                            </section>
                        ))}
                    </div>
                </Card>
            )}
            {trade?.status === "completed" && own && (
                <Card title="Undo trade">
                    <div className="tr-undo">
                        {trade.undo?.status === "pending" ? (
                            <>
                                <p role="status">
                                    {gang(trade.undo.requestedBy).name}{" "}
                                    requested an undo. Both gangs must agree
                                    before credits and holdings are returned.
                                </p>
                                <div className="cp-inline">
                                    {trade.undo.requestedBy === own ? (
                                        <Button
                                            variant="default"
                                            onClick={() =>
                                                act(
                                                    "undo-cancel",
                                                    trade.undo.id,
                                                    "Undo request cancelled.",
                                                )
                                            }
                                        >
                                            Cancel undo request
                                        </Button>
                                    ) : (
                                        <>
                                            <Button
                                                variant="default"
                                                onClick={() =>
                                                    act(
                                                        "undo-decline",
                                                        trade.undo.id,
                                                        "Undo request declined.",
                                                    )
                                                }
                                            >
                                                Decline undo
                                            </Button>
                                            <Button
                                                variant="success"
                                                icon={Undo2}
                                                onClick={() =>
                                                    act(
                                                        "undo-accept",
                                                        trade.undo.id,
                                                        "Trade undone. Credits and holdings returned.",
                                                    )
                                                }
                                            >
                                                Accept undo
                                            </Button>
                                        </>
                                    )}
                                </div>
                            </>
                        ) : (
                            <>
                                <p>
                                    Request the other player’s agreement to
                                    return all transferred credits and holdings
                                    and undo the original agreement.
                                </p>
                                <p className="cp-help">
                                    Holdings must still belong to the receiving
                                    gang and be available. Equipment must be in
                                    the stash. Credits reserved in other trades
                                    cannot be returned.
                                </p>
                                <Button
                                    variant="primary"
                                    icon={Undo2}
                                    onClick={() =>
                                        act(
                                            "undo-request",
                                            null,
                                            "Undo requested. The other player has been notified.",
                                        )
                                    }
                                >
                                    Request undo
                                </Button>
                            </>
                        )}
                    </div>
                </Card>
            )}
            {!trade && (
                <div className="tr-actions">
                    <p className="cp-help">
                        Opening a trade logs it and notifies the other gang’s
                        owner.
                    </p>
                    <Button
                        variant="success"
                        icon={Handshake}
                        disabled={!from || !to || !state.tradingEnabled}
                        onClick={async () => {
                            let id;
                            if (
                                await commit((s) => {
                                    id = T.openTrade(s, actor, from, to, offer);
                                }, "Trade opened. The other player has been notified.")
                            )
                                open(id);
                        }}
                    >
                        Open trade
                    </Button>
                </div>
            )}
            {trade && <TradeHistory trade={trade} />}
        </div>
    );
}

function TradeHistory({ trade }) {
    return (
        <Card title="Trade history">
            <ol className="tr-events">
                {[...trade.events].reverse().map((e, i) => (
                    <li key={i}>
                        <span className="cp-help">
                            {e.actor} · {new Date(e.at).toLocaleString("en-GB")}
                        </span>
                        <p>{e.text}</p>
                        {e.details && (
                            <div className="tr-event-offer">
                                <strong>{e.details.gangName} offered</strong>
                                <ul>
                                    <li>{e.details.credits}¢</li>
                                    {e.details.holdings.map((h) => (
                                        <li key={h.id}>{h.name} × 1</li>
                                    ))}
                                </ul>
                                {e.details.note && (
                                    <p className="tr-note-text">
                                        Offer note: {e.details.note}
                                    </p>
                                )}
                            </div>
                        )}
                    </li>
                ))}
            </ol>
        </Card>
    );
}

function TradeTime({ at }) {
    if (!at) return <span>time unavailable</span>;
    return (
        <time dateTime={at}>
            {new Date(at).toLocaleString("en-GB", {
                dateStyle: "medium",
                timeStyle: "short",
            })}
        </time>
    );
}
