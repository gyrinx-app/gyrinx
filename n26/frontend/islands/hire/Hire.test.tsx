import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { Hire } from "./Hire";
import type { HireProps } from "./types";

const props: HireProps = {
    scope: "gang",
    scopeLabel: "Gang list",
    scopeTabs: [
        { key: "gang", label: "Gang list", href: "/hire/" },
        {
            key: "supplementary",
            label: "Supplementary",
            href: "/hire/?list=supplementary",
        },
        { key: "all", label: "All profiles", href: "/hire/?list=all" },
    ],
    section: "",
    listingHref: "/hire/",
    priceFloor: 0,
    priceCeiling: 0,
    categories: [],
    categoryOptions: [],
    sections: [],
    gangName: "Ashen Choir",
    gangHref: "/gang/",
    owner: { name: "Keeper" },
    figures: {
        items: [],
        roster: { count: 0, rating: 0, groups: [], models: [] },
    },
    values: {
        list: "gang",
        section: "",
        profile: "",
        selection: "[]",
        name: "",
        paid: "",
        rate: "paid",
        request_key: "key",
        profile_name: "",
        choice_names: "[]",
        quoted: "0",
        review: "",
    },
    errors: {},
    confirmation: false,
    notice: "",
    messages: [
        { text: "Hired Vex.", tone: "success" },
        { text: "Not enough credits.", tone: "error" },
        { text: "Review the updated collection.", tone: "warning" },
    ],
    csrfToken: "csrf",
    action: "/hire/",
    commandHref: "/hire/command/",
    recoveryKey: "hire-test",
    back: "/hire/",
    signInHref: "/login/",
};

afterEach(() => {
    history.replaceState({}, "", "/");
    sessionStorage.clear();
    vi.unstubAllGlobals();
});

test("queued Hire outcomes retain their tone and can be dismissed independently", async () => {
    render(<Hire {...props} />);
    const alerts = screen.getAllByRole("alert");
    expect(alerts.map((alert) => alert.getAttribute("data-message"))).toEqual([
        "success",
        "error",
        "warning",
    ]);
    await userEvent.click(
        within(alerts[1]).getByRole("button", { name: "Dismiss" }),
    );
    expect(screen.queryByText("Not enough credits.")).toBeNull();
    expect(screen.getByText("Hired Vex.")).toBeTruthy();
    expect(screen.getByText("Review the updated collection.")).toBeTruthy();
});

test("Enter in search cannot start a hire and all scope links stay available", async () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    render(<Hire {...props} messages={[]} />);
    expect(
        screen.getByRole("heading", { name: "Hire fighters", level: 1 }),
    ).toBeTruthy();
    const navigation = screen.getByRole("navigation", {
        name: "Who can be hired",
    });
    expect(
        within(navigation)
            .getAllByRole("link")
            .map((link) => link.textContent),
    ).toEqual(["Gang list", "Supplementary", "All profiles"]);
    await userEvent.type(screen.getByRole("searchbox"), "Ganger{Enter}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
});

const listing: HireProps = {
    ...props,
    messages: [],
    section: "Fighters",
    priceCeiling: 100,
    categories: ["Specialists"],
    categoryOptions: ["Specialists"],
    sections: [
        {
            name: "Fighters",
            categories: [
                {
                    name: "Specialists",
                    entries: [
                        {
                            key: "medic",
                            name: "Medic",
                            profileType: "Specialist",
                            basePrice: 50,
                            previewHref: "/preview/",
                            confirmationHref:
                                "/hire/?section=Fighters&hire=medic",
                            groups: [
                                {
                                    choose: "any",
                                    offersChoice: true,
                                    options: [
                                        {
                                            key: "kit",
                                            name: "Medicae kit",
                                            price: 10,
                                            totalPrice: 60,
                                            default: false,
                                        },
                                    ],
                                },
                            ],
                        },
                    ],
                },
            ],
        },
    ],
};
function question(key: string, selection: string[] = []) {
    const quote = selection.length ? "60" : "50";
    return {
        values: {
            ...listing.values,
            profile: "medic",
            profile_name: "Medic",
            section: "Fighters",
            selection: JSON.stringify(selection),
            name: "",
            choice_names: JSON.stringify(selection.map(() => "Medicae kit")),
            quoted: quote,
            paid: quote,
            rate: "paid",
            request_key: key,
            review: "offer-" + key,
        },
        csrfToken: "fresh",
        back: "/hire/?section=Fighters",
        action: "/hire/?section=Fighters",
        commandHref: listing.commandHref,
        recoveryKey: listing.recoveryKey,
        signInHref: listing.signInHref,
    };
}
function json(data: unknown, status = 200) {
    return new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}
function saved(key: string, count: number) {
    return json({
        nextUrl: "",
        message: "Added Medic.",
        requestKey: key,
        figures: {
            items: [
                {
                    short: "Cr",
                    label: "Credits",
                    absent: "",
                    href: "",
                    value: 300 - 60 * count + "¢",
                },
            ],
            roster: { count, rating: count * 60, models: [], groups: [] },
        },
    });
}
function mountHouse(onReload?: () => void, page = listing) {
    history.replaceState({}, "", "/hire/");
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    render(<Hire {...page} onReload={onReload} />);
    return screen.getByRole("link", { name: "Hire Medic" });
}
const another = () =>
    screen.getByRole("button", { name: "Hire & add another" });
const modelName = () =>
    screen.getByRole("textbox", { name: "Name" }) as HTMLInputElement;

test("keeps the options from a direct link on returning to the list", async () => {
    const user = userEvent.setup();
    const trigger = mountHouse(undefined, {
        ...listing,
        ...question("direct", ["kit"]),
        confirmation: true,
        initialSelection: { medic: ["kit"] },
    });
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    const kit = screen.getByRole("checkbox", {
        name: /Medicae kit/,
    }) as HTMLInputElement;
    expect(kit.checked).toBe(true);
    expect(
        new URL((trigger as HTMLAnchorElement).href).searchParams.get(
            "selection",
        ),
    ).toBe('["kit"]');
});

test("changing the row during a slow read discards the earlier offer", async () => {
    const user = userEvent.setup();
    let resolve!: (value: Response) => void;
    const reply = new Promise<Response>((done) => {
        resolve = done;
    });
    const fetcher = vi
        .fn()
        .mockReturnValueOnce(reply)
        .mockResolvedValueOnce(json(question("second", ["kit"])));
    vi.stubGlobal("fetch", fetcher);
    const trigger = mountHouse();
    await user.click(trigger);
    await user.click(screen.getByRole("checkbox", { name: /Medicae kit/ }));
    await act(async () => resolve(json(question("first"))));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(location.search).toBe("");
    await user.click(trigger);
    await screen.findByRole("dialog", { name: "Hire Medic" });
    expect(
        (screen.getByRole("textbox", { name: "Price" }) as HTMLInputElement)
            .value,
    ).toBe("60");
});

test("hires twice without losing filters or options", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(json(question("a", ["kit"])))
        .mockResolvedValueOnce(saved("a", 1))
        .mockResolvedValueOnce(json(question("b", ["kit"])))
        .mockResolvedValueOnce(saved("b", 2));
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    const trigger = mountHouse();
    await user.type(screen.getByRole("searchbox"), "Medic");
    await user.click(screen.getByRole("checkbox", { name: /Medicae kit/ }));
    for (const [index, name] of ["Squint", "Wrench"].entries()) {
        await user.click(trigger);
        await screen.findByRole("dialog", { name: "Hire Medic" });
        expect(new URLSearchParams(location.search).get("selection")).toBe(
            '["kit"]',
        );
        expect(modelName().value).toBe("");
        await user.type(modelName(), name);
        await user.click(another());
        await screen.findByText(index === 0 ? "240¢" : "180¢");
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(trigger).toBe(document.activeElement);
        expect((screen.getByRole("searchbox") as HTMLInputElement).value).toBe(
            "Medic",
        );
        expect(
            (
                screen.getByRole("checkbox", {
                    name: /Medicae kit/,
                }) as HTMLInputElement
            ).checked,
        ).toBe(true);
        expect(location.search).toBe("?section=Fighters");
        const [href, init] = fetcher.mock.calls[1 + index * 2];
        expect(href).toBe(listing.commandHref);
        expect(Object.fromEntries(init.body)).toMatchObject({
            after: "another",
            selection: '["kit"]',
            name,
            request_key: index === 0 ? "a" : "b",
            csrfmiddlewaretoken: "fresh",
            review: index === 0 ? "offer-a" : "offer-b",
        });
        expect(sessionStorage.getItem(listing.recoveryKey)).toBeNull();
    }
    expect(fetcher).toHaveBeenCalledTimes(4);
});

test("refreshes a restored catalogue after leaving to equip", () => {
    const reload = vi.fn();
    mountHouse(reload);
    fireEvent(
        window,
        new PageTransitionEvent("pageshow", { persisted: false }),
    );
    expect(reload).not.toHaveBeenCalled();
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    expect(reload).toHaveBeenCalledTimes(1);
});

test("Back dismisses and Forward reads a fresh offer without a save", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(json(question("a")))
        .mockResolvedValueOnce(json(question("b")));
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    const trigger = mountHouse();
    await user.click(trigger);
    await screen.findByRole("dialog");
    const href = location.href;
    history.replaceState({}, "", "/hire/");
    fireEvent.popState(window);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
    history.replaceState({}, "", href);
    fireEvent.popState(window);
    await screen.findByRole("dialog");
    expect(
        (document.querySelector("[name=request_key]") as HTMLInputElement)
            .value,
    ).toBe("b");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(location.search).toBe("?section=Fighters");
    expect(fetcher).toHaveBeenCalledTimes(2);
});

test("refreshes an expired confirmation and keeps the custom payment and name", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(json(question("a")))
        .mockResolvedValueOnce(
            json(
                {
                    errors: { __all__: ["The price changed."] },
                    figures: props.figures,
                },
                409,
            ),
        )
        .mockResolvedValueOnce(json(question("b")))
        .mockResolvedValueOnce(saved("b", 1));
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    await user.click(mountHouse());
    await screen.findByRole("dialog");
    await user.type(modelName(), "Vex");
    const price = screen.getByRole("textbox", { name: "Price" });
    await user.clear(price);
    await user.type(price, "25");
    await user.click(
        screen.getByRole("checkbox", {
            name: "Use price paid for rating",
        }),
    );
    await user.click(another());
    await user.click(
        await screen.findByRole("button", { name: "Review hire" }),
    );
    await screen.findByRole("button", { name: "Hire & add another" });
    expect(modelName().value).toBe("Vex");
    expect(
        (screen.getByRole("textbox", { name: "Price" }) as HTMLInputElement)
            .value,
    ).toBe("25");
    await user.click(another());
    await screen.findByText("240¢");
    expect(Object.fromEntries(fetcher.mock.calls[3][1].body)).toMatchObject({
        name: "Vex",
        paid: "25",
        rate: "",
        request_key: "b",
        review: "offer-b",
    });
});

test("rejects the wrong offer, retries the read and never posts on cancel", async () => {
    const wrong = question("wrong");
    wrong.values.profile = "other";
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(json(wrong))
        .mockResolvedValueOnce(json(question("right")));
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    await user.click(mountHouse());
    await user.click(await screen.findByRole("button", { name: "Retry" }));
    await screen.findByRole("dialog", { name: "Hire Medic" });
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(fetcher.mock.calls.every(([, init]) => init.method !== "POST")).toBe(
        true,
    );
});

test("leaves a clean catalogue history entry before opening Equip", async () => {
    const navigate = vi.fn();
    const link = question("abc");
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(json(link))
        .mockResolvedValueOnce(
            json({
                nextUrl: "/equip/",
                requestKey: "abc",
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    history.replaceState({}, "", "/hire/");
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    render(<Hire {...listing} onNavigate={navigate} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Hire Medic" }));
    await user.click(
        await screen.findByRole("button", { name: "Hire & equip" }),
    );
    expect(navigate).toHaveBeenCalledWith("/equip/");
    expect(location.search).toBe("?section=Fighters");
    expect(
        screen.getByRole("link", { name: "Continue" }).getAttribute("href"),
    ).toBe("/equip/");
    expect(screen.getByText("Hire saved.")).toBeTruthy();
    expect(modelName().matches(":disabled")).toBe(true);
    const dialog = screen.getByRole("dialog");
    fireEvent.submit(dialog.querySelector("form")!);
    fireEvent(dialog, new Event("cancel", { cancelable: true }));
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(
        screen.queryByRole("button", { name: "Hire & add another" }),
    ).toBeNull();
    expect(sessionStorage.getItem(listing.recoveryKey)).toBeNull();
});
