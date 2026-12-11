import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi, afterEach } from "vitest";
import {
    CampaignAssetWorkflow as CampaignAssetForm,
    type CampaignAssetFormProps,
} from "./CampaignAssetForm";

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

const source = {
    catalogueHref: "/assets/add/?type=territory&group=faction",
    customHref: "/assets/add/?type=territory&source=custom&group=faction",
    customLabel: "Create custom territory",
};
const props: CampaignAssetFormProps = {
    kind: "custom",
    requestKey: "custom-save",
    recoveryKey: "actor:custom",
    action: source.customHref,
    cancelUrl: "/campaign/?group=faction#assets",
    title: source.customLabel,
    lead: "Created in this campaign, initially unclaimed.",
    csrfToken: "csrf",
    submitLabel: "Create",
    errors: [],
    breadcrumbs: [{ label: source.customLabel }],
    source,
    inputs: [
        {
            name: "name",
            id: "asset-name",
            label: "Name *",
            help: "",
            value: "Sump Bridge",
            errors: [],
            number: false,
        },
        {
            name: "income",
            id: "asset-income",
            label: "Income",
            help: "",
            value: "0",
            errors: [],
            number: true,
        },
    ],
    radios: {
        name: "asset_type",
        label: "Asset type *",
        errors: [],
        hidden: true,
        options: [
            {
                value: "territory",
                label: "Territory",
                description:
                    "Owned by one gang at a time and can be transferred.",
                checked: true,
            },
        ],
    },
};

it("preserves the locked type, zero income and source URL in the custom asset form", () => {
    render(<CampaignAssetForm {...props} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Create",
    }).form!;
    expect(form.getAttribute("action")).toBe(source.customHref);
    expect([...new FormData(form)]).toEqual([
        ["csrfmiddlewaretoken", "csrf"],
        ["request_key", "custom-save"],
        ["asset_type", "territory"],
        ["name", "Sump Bridge"],
        ["income", "0"],
    ]);
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(source.catalogueHref);
    expect(
        screen.queryByRole("navigation", { name: "Asset source" }),
    ).toBeNull();
});

it("keeps the ownership choice when the asset type label is refused", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            Response.json(
                { errors: { label_singular: ["This label exists."] } },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", fetch);
    const description = "Each gang that receives an asset owns its own.";
    render(
        <CampaignAssetForm
            {...props}
            inputs={[
                { ...props.inputs[0], name: "label_singular", label: "Label" },
            ]}
            kind="type"
            title="Add an asset type"
            submitLabel="Add asset type"
            radios={{
                name: "ownership",
                label: "Ownership *",
                errors: [],
                hidden: false,
                options: [
                    {
                        value: "pooled",
                        label: "Transferable",
                        description:
                            "One gang holds it at a time, and it can change hands.",
                        checked: true,
                    },
                    {
                        value: "held-one-each",
                        label: "Inherent",
                        description,
                        checked: false,
                    },
                ],
            }}
        />,
    );
    const option = screen.getByRole("radio", { name: /Inherent/ });
    expect(screen.getByText(description).closest(".truncate")).toBeNull();
    fireEvent.click(option);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Add asset type",
    }).form!;
    fireEvent.submit(form);
    expect((await screen.findByRole("alert")).textContent).toContain(
        "Please fix 1 issue in the form.",
    );
    const invalid = screen.getByLabelText("Label");
    expect(invalid.getAttribute("aria-invalid")).toBe("true");
    expect(
        document.getElementById(invalid.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toContain("This label exists.");
    fireEvent.change(invalid, { target: { value: "Fresh name" } });
    expect(screen.queryByRole("alert")).toBeNull();
    expect(invalid.hasAttribute("aria-invalid")).toBe(false);
    expect(option).toHaveProperty("checked", true);
    expect(fetch.mock.calls[0][1].body.get("ownership")).toBe("held-one-each");
});

it("retries the same holdings and request key after remount with fresh CSRF", async () => {
    const page = {
        ...props,
        kind: "catalogue" as const,
        source,
        requestKey: "old-key",
        recoveryKey: "actor:campaign:catalogue",
        selection: {
            selected: ["a", "b"],
            options: [
                { value: "a", label: "Mine", description: "" },
                { value: "b", label: "Bridge", description: "" },
            ],
        },
        income: props.inputs[1],
        selectionErrors: [],
        empty: "",
        emptyNext: { label: "Back", href: "/" },
    };
    const fetch = vi.fn().mockRejectedValue(new TypeError("lost reply"));
    vi.stubGlobal("fetch", fetch);
    const first = render(<CampaignAssetForm {...page} />);
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    render(
        <CampaignAssetForm
            {...page}
            csrfToken="fresh"
            requestKey="new-key"
            selection={{ ...page.selection, selected: [] }}
        />,
    );
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: "Mine" })
            .checked,
    ).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const body = fetch.mock.calls[1][1].body;
    expect(body.getAll("asset")).toEqual(["a", "b"]);
    expect(body.get("request_key")).toBe("old-key");
    expect(body.get("csrfmiddlewaretoken")).toBe("fresh");
});

it("carries the current checked assets and catalogue settings into custom creation", () => {
    const href =
        "/assets/add/?type=territory&sort=-wealth&group=faction&source=custom";
    render(
        <CampaignAssetForm
            {...props}
            kind="catalogue"
            source={{ ...source, customHref: href }}
            selection={{
                selected: ["a"],
                options: [
                    { value: "a", label: "Mine", description: "" },
                    { value: "b", label: "Bridge", description: "" },
                ],
            }}
            recoveryKey="test-catalogue"
            requestKey="request"
            selectionErrors={[]}
            income={props.inputs[1]}
            empty=""
            emptyNext={{ href: "/", label: "Back" }}
        />,
    );
    function check(values: string[]) {
        const link = screen.getByRole<HTMLAnchorElement>("link", {
            name: source.customLabel,
        });
        const params = new URL(link.href).searchParams;
        expect(params.getAll("selected")).toEqual(values);
        params.delete("selected");
        expect(params.toString()).toBe(
            new URL(href, location.href).searchParams.toString(),
        );
    }
    check(["a"]);
    fireEvent.click(screen.getByRole("checkbox", { name: "Mine" }));
    check([]);
    fireEvent.click(screen.getByRole("button", { name: "All" }));
    check(["a", "b"]);
    fireEvent.click(screen.getByRole("button", { name: "None" }));
    check([]);
});

it("keeps the catalogue selection after a rejected batch", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            Response.json(
                { errors: { asset: ["Review this selection."] } },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", fetch);
    render(
        <CampaignAssetForm
            {...props}
            kind="catalogue"
            source={source}
            selection={{
                selected: ["a", "b"],
                options: [
                    { value: "a", label: "Mine", description: "" },
                    { value: "b", label: "Bridge", description: "" },
                ],
            }}
            recoveryKey="test-catalogue"
            requestKey="batch-key"
            selectionErrors={[]}
            income={props.inputs[1]}
            empty=""
            emptyNext={{ href: "/", label: "Back" }}
        />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
        "Review this selection.",
    );
    expect(fetch.mock.calls[0][1].body.getAll("asset")).toEqual(["a", "b"]);
    expect(fetch.mock.calls[0][1].body.get("request_key")).toBe("batch-key");
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: "Bridge" })
            .checked,
    ).toBe(true);
});

it("retains the custom asset name and income after a refused save", async () => {
    const fetch = vi.fn().mockResolvedValue(
        Response.json(
            {
                errors: {
                    name: ["This name is in use."],
                    income: ["Check the income."],
                },
            },
            { status: 422 },
        ),
    );
    vi.stubGlobal("fetch", fetch);
    render(<CampaignAssetForm {...props} />);
    fireEvent.change(screen.getByLabelText("Income"), {
        target: { value: "25" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
        "Please fix 2 issues in the form.",
    );
    const invalid = screen.getByLabelText("Name *");
    expect(invalid.getAttribute("aria-invalid")).toBe("true");
    expect(
        document.getElementById(invalid.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toContain("This name is in use.");
    fireEvent.change(invalid, { target: { value: "Fresh name" } });
    expect(screen.getByRole("alert").textContent).toContain(
        "Please fix 1 issue in the form.",
    );
    expect(screen.getByText("Check the income.")).toBeTruthy();
    expect(invalid.hasAttribute("aria-invalid")).toBe(false);
    expect(screen.getByLabelText("Income")).toHaveProperty("value", "25");
    expect(fetch.mock.calls[0][1].body.get("asset_type")).toBe("territory");
    expect(fetch.mock.calls[0][1].body.get("name")).toBe("Sump Bridge");
});

it("restores a custom asset draft and retries its original creation key", async () => {
    const fetch = vi.fn().mockRejectedValue(new TypeError("Connection lost"));
    vi.stubGlobal("fetch", fetch);
    const first = render(<CampaignAssetForm {...props} />);
    fireEvent.change(screen.getByLabelText("Income"), {
        target: { value: "39" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    render(
        <CampaignAssetForm
            {...props}
            requestKey="another-key"
            csrfToken="fresh"
        />,
    );
    expect(screen.getByLabelText("Income")).toHaveProperty("value", "39");
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const body = fetch.mock.calls[1][1].body;
    expect(body.get("request_key")).toBe("custom-save");
    expect(body.get("income")).toBe("39");
    expect(body.get("csrfmiddlewaretoken")).toBe("fresh");
});
