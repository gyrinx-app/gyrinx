import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi, afterEach } from "vitest";
import {
    CampaignAssetForm,
    type CampaignAssetFormProps,
} from "./CampaignAssetForm";

afterEach(() => vi.unstubAllGlobals());

const source = {
    catalogueHref: "/assets/add/?type=territory&group=faction",
    customHref: "/assets/add/?type=territory&source=custom&group=faction",
    customLabel: "Create custom territory",
};
const props: CampaignAssetFormProps = {
    kind: "custom",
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

it("preserves the locked type, zero income and source URL in a native POST", () => {
    render(<CampaignAssetForm {...props} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Create",
    }).form!;
    expect(form.getAttribute("action")).toBe(source.customHref);
    expect([...new FormData(form)]).toEqual([
        ["csrfmiddlewaretoken", "csrf"],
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

it("keeps full ownership descriptions and posts the new selection", () => {
    const description = "Each gang that receives an asset owns its own.";
    render(
        <CampaignAssetForm
            {...props}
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
    expect(new FormData(form).get("ownership")).toBe("held-one-each");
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
