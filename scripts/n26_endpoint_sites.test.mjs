import assert from "node:assert/strict";
import { test } from "node:test";
import { clientSites, playerMounts } from "./n26_endpoint_sites.mjs";
import { isFrontendSource } from "./n26_frontend_source.mjs";

test("shared workflow directories stay visible to the design and endpoint checks", () => {
    for (const file of [
        "campaign-settings/EditAssetType.tsx",
        "future/child/save.ts",
        "islands/new/entry.tsx",
    ]) {
        assert.equal(isFrontendSource("n26/frontend/" + file), true, file);
    }
    for (const file of [
        "test/actions.ts",
        "tooling/tool.ts",
        "generated/schema.ts",
        "ui/Demo.test.tsx",
        "shared/example.spec.ts",
        "ui/global.d.ts",
    ]) {
        assert.equal(isFrontendSource("n26/frontend/" + file), false, file);
    }
});

test("finds native forms and new command sites even when a workflow already submits another command", () => {
    const sites = clientSites(
        "Feature.tsx",
        `
        import { NativeFormPage as Native, postForm as send } from "./ui";
        function Feature() {
            function save() { return send("/credits", body, token); }
            return <><Native /><form method="POST" onSubmit={save}/><form method="get"/><button formMethod="post"/></>;
        }
    `,
    );
    assert.deepEqual(sites, [
        "Feature.tsx#Feature.save postForm",
        "Feature.tsx#Feature form NativeFormPage native",
        "Feature.tsx#Feature form form save",
        "Feature.tsx#Feature form button native",
    ]);
});

test("distinguishes mutations, reads, reloads and workflow handoffs", () => {
    const sites = clientSites(
        "commands.ts",
        `
        function submit() {
            fetch("/receipt");
            fetch("/receipt", {method: "GET"});
            fetch("/receipt", {method: "POST"});
            window.location.reload();
            location.assign(nextUrl);
            useWorkflowForm({interpret() {return {kind:"completed"}}});
            useWorkflowForm({interpret() {return {kind:"completed"}},onComplete() {applyReceipt()}});
        }
    `,
    );
    assert.deepEqual(
        sites.map((s) => s.split(" ").slice(1).join(" ")),
        [
            "fetch write",
            "reload",
            "useWorkflowForm",
            "implicit reload",
            "useWorkflowForm",
        ],
    );
});

test("registers fetch options whose method cannot be proven read-only", () => {
    assert.deepEqual(
        clientSites(
            "requests.ts",
            `
            const options = {method: "POST"};
            function save() { fetch(url, options); }
            function overridden() { fetch(url, {method: "GET", ...options}); }
            function dynamic() { fetch(url, {[field]: value}); }
            function read() { fetch(url, {...options, method: "GET"}); }
        `,
        ),
        ["save", "overridden", "dynamic"].map(
            (name) => `requests.ts#${name} fetch write`,
        ),
    );
});

test("uses the Request method unless fetch overrides it", () => {
    assert.deepEqual(
        clientSites(
            "receipt.ts",
            `
            function save() { fetch(new Request(url, {method: "POST"})); }
            function inherit() { fetch(new Request(url, options), {headers}); }
            function read() { fetch(new Request(url, {method: "POST"}), {method: "GET"}); }
            function plain() { fetch(new Request(url)); }
        `,
        ),
        ["save", "inherit"].map((name) => `receipt.ts#${name} fetch write`),
    );
});

test("finds Dialog POST forms and their submission handlers", () => {
    assert.deepEqual(
        clientSites(
            "Dialog.tsx",
            `
            import {Dialog as Modal} from "./ui";
            function Page() {
                return <><Modal formProps={{method:"post"}} onSubmit={form.save}/>
                    <Modal formProps={options}/>
                    <ScheduleForm formProps={{method:"POST"}} onSubmit={commit}/>
                    <Modal formProps={{method:"get"}}/></>;
            }
        `,
        ),
        [
            "Dialog.tsx#Page form Dialog save",
            "Dialog.tsx#Page form Dialog native",
            "Dialog.tsx#Page form ScheduleForm commit",
        ],
    );
});

test("counts both player mount tags and ignores commented examples", () => {
    assert.deepEqual(
        playerMounts(
            "page.html",
            `
        {% react_island "crew" props %}{% react_host 'crew' props %}
        {# {% react_host "retired" props %} #}
        {% comment %}{% react_island "draft" props %}{% endcomment %}
    `,
        ),
        Array(2).fill({ site: "page.html#crew", island: "crew" }),
    );
});
