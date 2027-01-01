import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Injury, type InjuryProps } from "./Injury";

const navigate = vi.fn();
const props: InjuryProps = {
    name: "Vale",
    ally: "Harbour guild",
    available: true,
    last: true,
    strong: true,
    face: null,
    revision: "agreed",
    canRecord: true,
    receipt: null,
    correction: "",
    href: "/watch/alliances/vale/injury/",
    gangHref: "/watch/",
    gangName: "Watch",
    allianceHref: "/watch/alliances/",
    requestKey: "key",
    csrfToken: "csrf",
    recoveryKey: "recovery",
    onNavigate: navigate,
};
const receipt = {
    key: "saved",
    face: 6,
    decision: "decline" as const,
    ended: true,
    result: "Left gang",
};
const requests: URLSearchParams[] = [];
const post = vi.fn<(body: URLSearchParams) => Promise<Response>>();
const button = (name: string) => screen.getByRole("button", { name });
const click = (name: string) => userEvent.click(button(name));
const choose = (value: string) =>
    userEvent.selectOptions(
        screen.getByRole("combobox", { name: "Record my roll" }),
        value,
    );
function reply(data: unknown, status = 200) {
    return new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}
beforeEach(() => {
    navigate.mockClear();
    sessionStorage.clear();
    requests.length = 0;
    post.mockReset().mockImplementation(async (body) =>
        body.get("intent") === "roll"
            ? reply({ outcome: "rolled", face: 6 })
            : reply({
                  outcome: "saved",
                  requestKey: "key",
                  destination: props.href,
              }),
    );
    vi.stubGlobal(
        "fetch",
        vi.fn(async (address: string, options: RequestInit) => {
            expect([props.href, props.href + "?recover=1"]).toContain(address);
            expect(options.method).toBe("POST");
            const data = new URLSearchParams(String(options.body));
            requests.push(data);
            return post(data);
        }),
    );
});
afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});

test("puts Back beside the injury submission and clears the unsaved roll", async () => {
    render(<Injury {...props} />);
    await choose("3");
    expect(screen.queryByRole("link", { name: "Gang sheet" })).toBeNull();
    expect(button("Record injury").parentElement).toBe(
        button("Back").parentElement,
    );
    await click("Back");
    expect(navigate).toHaveBeenCalledWith(props.allianceHref);
    expect(sessionStorage.length).toBe(0);
    expect(requests).toHaveLength(0);
});

test("keeps the generated injury through reload and resolves a last replacement before saving", async () => {
    const view = render(<Injury {...props} />);
    await click("Roll in Gyrinx");
    expect(
        await screen.findByRole("img", { name: "A die showing 6" }),
    ).toBeTruthy();
    expect(button("Record injury").hasAttribute("disabled")).toBe(true);
    expect(screen.getByText(/Declining ends the alliance/)).toBeTruthy();
    expect(requests[0].get("intent")).toBe("roll");
    view.unmount();
    render(<Injury {...props} />);
    expect(screen.getByRole("img", { name: "A die showing 6" })).toBeTruthy();
    await userEvent.click(
        screen.getByRole("radio", { name: /Accept replacement/ }),
    );
    expect(
        screen.getByText("The replacement keeps the alliance active."),
    ).toBeTruthy();
    await click("Record injury");
    expect(requests).toHaveLength(2);
    expect(Object.fromEntries(requests[1])).toEqual({
        request_key: "key",
        revision: "agreed",
        intent: "save",
        face: "6",
        decision: "accept",
        correction: "",
        csrfmiddlewaretoken: "csrf",
    });
    expect(navigate).toHaveBeenCalledWith(props.href);
    expect(sessionStorage.length).toBe(0);
});

test("the receipt links an ended agreement to a single injury correction", async () => {
    const first = render(
        <Injury {...props} canRecord={false} receipt={receipt} />,
    );
    const link = screen.getByRole("link", { name: "Correct injury" });
    expect(link.getAttribute("href")).toBe(props.href + "?correct=saved");
    expect(screen.getByText("Replacement declined.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Record injury" })).toBeNull();
    first.unmount();
    render(
        <Injury
            {...props}
            receipt={receipt}
            correction={receipt.key}
            face={6}
        />,
    );
    expect(button("Save correction").hasAttribute("disabled")).toBe(true);
    await choose("4");
    expect(
        screen.queryByRole("radio", { name: /Accept replacement/ }),
    ).toBeNull();
    expect(screen.getByText(/In Recovery. The fighter/)).toBeTruthy();
    await click("Save correction");
    expect(requests[0].get("correction")).toBe(receipt.key);
    expect(requests[0].get("face")).toBe("4");
    expect(requests[0].get("decision")).toBe("");
    expect(navigate).toHaveBeenCalledWith(props.href);
});

test("changing the physical roll clears the earlier replacement decision", async () => {
    render(<Injury {...props} />);
    await choose("6");
    await userEvent.click(
        screen.getByRole("radio", { name: /Decline replacement/ }),
    );
    expect(screen.getByText(/Your last delegate leaves/)).toBeTruthy();
    await choose("1");
    expect(screen.getByText(/Out Cold. The fighter/)).toBeTruthy();
    await click("Record injury");
    expect(requests[0].get("face")).toBe("1");
    expect(requests[0].get("decision")).toBe("");
});

test("a retry sends the original roll and request key after the page changes", async () => {
    post.mockRejectedValueOnce(new Error("lost response"));
    const first = render(<Injury {...props} available={false} />);
    await choose("6");
    expect(
        screen.queryByRole("radio", { name: /Accept replacement/ }),
    ).toBeNull();
    await click("Record injury");
    expect(await screen.findByText("Confirm the earlier save")).toBeTruthy();
    first.unmount();
    render(
        <Injury
            {...props}
            receipt={receipt}
            requestKey="new-key"
            canRecord={false}
        />,
    );
    await click("Retry save");
    expect(vi.mocked(fetch).mock.calls.at(-1)?.[0]).toBe(
        props.href + "?recover=1",
    );
    expect(requests[0].toString()).toBe(requests[1].toString());
    expect(navigate).toHaveBeenCalledWith(props.href);
});
