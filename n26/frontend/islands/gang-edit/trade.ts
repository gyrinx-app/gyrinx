type Member = {
    id: string;
    name: string;
    equipHref: string;
};

type Balance = { available: number; spent: number; remaining: number };

export type Offer = {
    amountLabel: string;
    amountDescription: string;
    emptyMessage: string;
    groups: {
        name: string;
        options: { key: string; name: string; points: number }[];
    }[];
};

export type Receipt = Balance & {
    sources: string;
    visitors: string[];
    roster: Member[];
};

type Activity = {
    href: string;
    revision: string;
    requestKey: string;
    activity: string;
};

export type Founding = Activity & {
    act: "start" | "finish" | "reopen" | "";
    allowances: (Balance & Member)[];
};

export type TradeSettings = {
    tab: "trade-points";
    action: string;
    viewer: string;
    csrfToken: string;
    excludedType: string;
    manual: boolean;
    visit: Activity &
        ({ receipt: Receipt; offer: null } | { receipt: null; offer: Offer });
    founding: Founding;
};

function local(href: unknown): href is string {
    return (
        typeof href === "string" &&
        href.startsWith("/") &&
        new URL(href, location.href).origin === location.origin
    );
}

function present(value: unknown) {
    return typeof value === "string" && value !== "";
}

function balance(row: Balance) {
    return (
        Number.isInteger(row?.available) &&
        Number.isInteger(row.spent) &&
        Number.isInteger(row.remaining)
    );
}

function member(row: Member) {
    return (
        present(row?.id) &&
        typeof row.name === "string" &&
        (row.equipHref === "" || local(row.equipHref))
    );
}

export function isTradeSettings(
    data: unknown,
    action: string,
    viewer: string,
    href: string,
): data is TradeSettings {
    const next = data as TradeSettings | undefined;
    if (
        next?.tab !== "trade-points" ||
        next.action !== action ||
        next.viewer !== viewer ||
        !present(next.csrfToken) ||
        typeof next.excludedType !== "string" ||
        typeof next.manual !== "boolean"
    )
        return false;
    const { visit, founding } = next;
    if (
        !present(visit?.requestKey) ||
        !present(visit.revision) ||
        !local(visit.href) ||
        new URL(visit.href, location.href).pathname !==
            new URL(href, location.href).pathname ||
        !present(founding?.requestKey) ||
        typeof founding.activity !== "string" ||
        !local(founding.href) ||
        !["start", "finish", "reopen", ""].includes(founding.act) ||
        (founding.act && !present(founding.revision)) ||
        !Array.isArray(founding.allowances) ||
        !founding.allowances.every((row) => member(row) && balance(row))
    )
        return false;
    return visit.receipt
        ? present(visit.activity) &&
              balance(visit.receipt) &&
              typeof visit.receipt.sources === "string" &&
              visit.offer === null &&
              Array.isArray(visit.receipt.visitors) &&
              visit.receipt.visitors.every(
                  (name) => typeof name === "string",
              ) &&
              Array.isArray(visit.receipt.roster) &&
              visit.receipt.roster.every(member)
        : visit.activity === "" &&
              typeof visit.offer?.amountLabel === "string" &&
              typeof visit.offer.amountDescription === "string" &&
              typeof visit.offer.emptyMessage === "string" &&
              Array.isArray(visit.offer.groups) &&
              visit.offer.groups.every(
                  (group) =>
                      typeof group?.name === "string" &&
                      Array.isArray(group.options) &&
                      group.options.every(
                          (option) =>
                              present(option?.key) &&
                              typeof option.name === "string" &&
                              Number.isInteger(option.points),
                      ),
              );
}

// A cycle may send a player here to finish one specific visit.
export function cycleReturn(value: unknown, href: string) {
    const query = new URL(href, location.href).searchParams;
    if (
        !query.get("visit") ||
        typeof value !== "string" ||
        !value ||
        value !== query.get("return_url")
    )
        return "";
    const target = new URL(value, location.href);
    return target.origin === location.origin ? target.href : "";
}
