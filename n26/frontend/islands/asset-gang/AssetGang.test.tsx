import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { captureSuccessToasts } from "../../test/toasts";
import { useHoldingDialog } from "../../ui/AssetGang";
import { expect, it, vi, afterEach } from "vitest";
import { AssetGang, type AssetGangProps } from "../../ui/AssetGang";

const choir = {
    value: "choir",
    label: "The Ashen Choir",
    description: "Goliath · vex",
    checked: false,
};

const kings = {
    value: "kings",
    label: "The Rust Kings",
    description: "Escher · nyx",
    checked: true,
};

const assign: AssetGangProps = {
    requestKey: "key",
    revision: "1",
    recoveryKey: "test-ownership",
    presentation: "page",
    title: "Assign Old Ruins",
    verb: "Assign",
    action: "/n26/campaigns/dust/assets/ruins/assign/",
    csrfToken: "csrf",
    cancelUrl: "/n26/campaigns/dust/#assets",
    legend: "Gang",
    empty: "No gangs in this campaign yet.",
    heldBy: "",
    errors: [],
    membershipErrors: [],
    gangs: [choir, kings],
    breadcrumbs: [
        {
            label: "",
            person: { name: "arbitrator", href: "/people/arbitrator/" },
        },
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        { label: "Assign" },
    ],
};

function submitted(name: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", { name }).form!;
    return { form, data: new FormData(form) };
}

it("posts the selected gang from the page", () => {
    render(<AssetGang {...assign} />);
    const { form, data } = submitted("Assign");
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(assign.action);
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(data.get("membership")).toBe("kings");
    fireEvent.click(screen.getByRole("radio", { name: /The Ashen Choir/ }));
    expect(submitted("Assign").data.get("membership")).toBe("choir");
    expect(screen.getByText("Goliath · vex")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(assign.cancelUrl);
});

it("boxes the gang choice and leaves the page heading and actions outside", () => {
    render(<AssetGang {...assign} />);
    const card = screen.getByRole("group", { name: "Gang" }).closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    expect(
        card?.contains(
            screen.getByRole("heading", { name: "Assign Old Ruins", level: 1 }),
        ),
    ).toBe(false);
    expect(card?.contains(screen.getByRole("button", { name: "Assign" }))).toBe(
        false,
    );
    expect(card?.contains(screen.getByRole("link", { name: "Cancel" }))).toBe(
        false,
    );
    expect(screen.getByText("Goliath · vex").className).not.toContain(
        "truncate",
    );
});

it("names the holder and the receiving gang when handing an asset over", () => {
    render(
        <AssetGang
            {...assign}
            title="Hand over Old Ruins"
            verb="Hand over"
            legend="Receiving gang"
            heldBy="The Ashen Choir"
            warning="The Ashen Choir’s alliance ends."
            gangs={[kings]}
            breadcrumbs={assign.breadcrumbs
                .slice(0, 3)
                .concat([{ label: "Hand over" }])}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "Hand over Old Ruins" }),
    ).toBeTruthy();
    expect(screen.getByText("Currently held by The Ashen Choir.")).toBeTruthy();
    expect(screen.getByText("The Ashen Choir’s alliance ends.")).toBeTruthy();
    expect(screen.getByRole("group", { name: "Receiving gang" })).toBeTruthy();
    expect(screen.queryByRole("radio", { name: /The Ashen Choir/ })).toBeNull();
    expect(submitted("Hand over").data.get("membership")).toBe("kings");
});

it("says when the campaign has no gang to assign to", () => {
    render(<AssetGang {...assign} gangs={[]} />);
    expect(screen.getByText("No gangs in this campaign yet.")).toBeTruthy();
    expect(screen.queryByRole("radio")).toBeNull();
});

it("shows the gang error on the choice", () => {
    render(
        <AssetGang
            {...assign}
            membershipErrors={["Select a gang."]}
            errors={["That gang is not in this campaign."]}
        />,
    );
    expect(screen.getByText("Select a gang.")).toBeTruthy();
    expect(screen.getByText("That gang is not in this campaign.")).toBeTruthy();
    const card = screen.getByRole("group", { name: "Gang" }).closest("section");
    expect(card?.contains(screen.getByText("Select a gang."))).toBe(true);
    expect(
        card?.contains(screen.getByText("That gang is not in this campaign.")),
    ).toBe(false);
});

it("focuses the selected gang when the dialog opens", () => {
    render(<AssetGang {...assign} presentation="dialog" />);
    expect(document.activeElement).toBe(
        screen.getByRole("radio", { name: /The Rust Kings/ }),
    );
});

it("focuses the first gang when the dialog has no selection", () => {
    render(
        <AssetGang
            {...assign}
            presentation="dialog"
            gangs={assign.gangs.map((gang) => ({ ...gang, checked: false }))}
        />,
    );
    expect(document.activeElement).toBe(
        screen.getByRole("radio", { name: /The Ashen Choir/ }),
    );
});

it("leaves focus alone on the full page", () => {
    render(<AssetGang {...assign} />);
    expect(document.activeElement).not.toBe(
        screen.getByRole("radio", { name: /The Rust Kings/ }),
    );
});

it("draws dialog choices without a second form", () => {
    const { container } = render(
        <AssetGang {...assign} presentation="dialog" heldBy="" />,
    );
    expect(container.querySelector("form")).toBeNull();
    expect(
        container.querySelector("input[name=csrfmiddlewaretoken]"),
    ).toBeNull();
    expect(screen.getByRole("radio", { name: /The Rust Kings/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Assign" })).toBeNull();
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
    const card = screen.getByRole("group", { name: "Gang" }).closest("section");
    expect(card?.className).toContain("n26-form-section-card");
});

it("keeps the page submit busy after it is sent", () => {
    render(<AssetGang {...assign} />);
    const { form } = submitted("Assign");
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Assign" })
            .disabled,
    ).toBe(true);
});

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

it("updates ownership without replacing neighbouring controls", async () => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    const toasts = captureSuccessToasts();
    function Table() {
        const [message, setMessage] = useState("");
        const ownership = useHoldingDialog((result) =>
            setMessage(result.message),
        );
        return (
            <>
                <input aria-label="Search" />
                <button onClick={() => void ownership.open(assign.action)}>
                    Open
                </button>
                {ownership.dialog}
                <p>{message}</p>
            </>
        );
    }
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(assign))
        .mockResolvedValueOnce(
            Response.json(
                { errors: { membership: ["Choose an active gang."] } },
                { status: 422 },
            ),
        )
        .mockResolvedValueOnce(
            Response.json({
                requestKey: assign.requestKey,
                message: "Assigned to the Choir.",
                nextUrl: assign.cancelUrl,
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    render(<Table />);
    const search = screen.getByRole("textbox");
    fireEvent.change(search, { target: { value: "Ruins" } });
    fireEvent.click(screen.getByText("Open"));
    fireEvent.click(await screen.findByRole("button", { name: "Assign" }));
    expect(await screen.findByText("Choose an active gang.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: /The Ashen Choir/ }));
    fireEvent.click(screen.getByRole("button", { name: "Assign" }));
    expect(await screen.findByText("Assigned to the Choir.")).toBeTruthy();
    expect(toasts).toEqual(["Assigned to the Choir."]);
    expect(fetcher.mock.calls[2][1].body.get("membership")).toBe("choir");
    expect(screen.getByRole("textbox")).toBe(search);
    expect(search).toHaveProperty("value", "Ruins");
});
