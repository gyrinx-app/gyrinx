import assert from "node:assert/strict";
import { test } from "node:test";
import { clientSites, playerMounts } from "./n26_endpoint_sites.mjs";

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
