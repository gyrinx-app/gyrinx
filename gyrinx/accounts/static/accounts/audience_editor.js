// Django admin saves one validated JSON field. Only the criteria supplied by
// the server are editable, including the available groups and value types.
document.addEventListener("DOMContentLoaded", () => {
    const editor = document.querySelector(".audience-editor");
    if (!editor) return;

    const field = editor.querySelector("textarea");
    const criteria = JSON.parse(editor.querySelector("script").textContent);
    const rules = editor.querySelector(".audience-rules");
    const results = editor.querySelector('[role="status"]');
    const [search, username] = editor.querySelectorAll(
        ".audience-preview input",
    );
    const preview = editor.querySelector(".audience-preview button");
    const defaultRule = () => ({
        field: "gangs",
        edition: "combined",
        op: "gte",
        value: 1,
    });
    const newGroup = () => ({ match: "all", conditions: [defaultRule()] });
    const root = JSON.parse(field.value || "null") ?? newGroup();
    let pending;

    function element(tag, text, className) {
        const el = document.createElement(tag);
        if (text !== undefined) el.textContent = text;
        if (className) el.className = className;
        return el;
    }

    function clearPreview() {
        pending?.abort();
        preview.disabled = false;
        results.replaceChildren();
    }

    function changed() {
        field.value = JSON.stringify(root);
        clearPreview();
    }

    function button(text, click) {
        const el = element("button", text, "button");
        el.type = "button";
        el.addEventListener("click", click);
        return el;
    }

    function select(label, options, rule, key, onChange) {
        const el = element("select");
        el.setAttribute("aria-label", label);
        for (const { value, label } of options)
            el.add(new Option(label, String(value)));
        if (rule[key] === undefined) rule[key] = options[0]?.value;
        el.value = String(rule[key]);
        el.required = true;
        el.addEventListener("change", () => {
            rule[key] = options[el.selectedIndex].value;
            onChange?.();
            changed();
        });
        return el;
    }

    function input(label, type, rule, key) {
        const el = element("input");
        el.type = type;
        el.required = true;
        el.setAttribute("aria-label", label);
        if (type === "number") el.min = 0;
        el.value = rule[key] ?? "";
        el.addEventListener("input", () => {
            rule[key] = type === "number" ? el.valueAsNumber : el.value;
            changed();
        });
        return el;
    }

    function condition(rule) {
        const row = element("div", undefined, "audience-controls");
        const controls = element("div", undefined, "audience-controls");
        const fields = criteria.map(({ field, label }) => ({
            value: field,
            label,
        }));
        row.append(
            select("Condition", fields, rule, "field", () => {
                for (const key of Object.keys(rule)) {
                    if (key !== "field") delete rule[key];
                }
                renderControls();
            }),
            controls,
        );

        function renderControls() {
            controls.replaceChildren();
            const spec = criteria.find((item) => item.field === rule.field);
            if (!spec) return;
            if (spec.editions.length) {
                controls.append(
                    select("Edition", spec.editions, rule, "edition"),
                );
            }
            const end = element("span");
            function renderEnd() {
                if (rule.op === "between") {
                    end.append(" and ", input("End date", "date", rule, "end"));
                } else {
                    end.replaceChildren();
                    delete rule.end;
                }
            }
            controls.append(
                select("Comparison", spec.operators, rule, "op", renderEnd),
            );
            if (spec.type === "select") {
                const value = select("Value", spec.choices, rule, "value");
                controls.append(value);
                if (value.selectedIndex < 0) {
                    const warning = element(
                        "span",
                        "Choose an available value.",
                    );
                    controls.append(warning);
                    value.addEventListener("change", () => warning.remove());
                }
            } else {
                controls.append(input("Value", spec.type, rule, "value"));
            }
            if (spec.units.length) {
                controls.append(select("Unit", spec.units, rule, "unit"));
            }
            controls.append(end);
            renderEnd();
        }
        renderControls();
        return row;
    }

    function group(rule, nested) {
        const section = element("div", undefined, "audience-group");
        const match = select(
            "Match",
            [
                { value: "all", label: "All" },
                { value: "any", label: "Any" },
            ],
            rule,
            "match",
        );
        const list = element("div");
        const actions = element("div", undefined, "audience-controls");
        section.append("Match ", match, " of these conditions", list, actions);

        function append(child) {
            const isGroup = child.conditions !== undefined;
            const row = element("div", undefined, "audience-row");
            const remove = button(isGroup ? "Remove group" : "Remove", () => {
                const next =
                    row.nextElementSibling ?? row.previousElementSibling;
                rule.conditions.splice(rule.conditions.indexOf(child), 1);
                row.remove();
                (next?.querySelector("select") ?? actions.firstChild).focus();
                changed();
            });
            row.append(isGroup ? group(child, true) : condition(child), remove);
            list.append(row);
            return row;
        }

        function add(child) {
            rule.conditions.push(child);
            append(child).querySelector("select").focus();
            changed();
        }
        rule.conditions.forEach(append);
        actions.append(button("+ Add condition", () => add(defaultRule())));
        if (!nested)
            actions.append(button("+ Add group", () => add(newGroup())));
        return section;
    }

    function explain(result) {
        const block = element("div", undefined, "audience-explanation");
        const verdict = result.matched ? "Pass" : "Fail";
        if (result.conditions) {
            const mode = result.match === "all" ? "All" : "Any";
            block.append(element("strong", mode + " · " + verdict));
            for (const child of result.conditions) block.append(explain(child));
        } else {
            block.append(
                element("strong", verdict + " · " + result.label),
                " — " + result.actual + " (requires " + result.expected + ")",
            );
        }
        return block;
    }

    async function runPreview() {
        clearPreview();
        if (editor.querySelector(":invalid")) {
            editor.querySelector(":invalid").reportValidity();
            return;
        }
        const request = new AbortController();
        pending = request;
        preview.disabled = true;
        results.textContent = "Checking accounts…";
        try {
            const response = await fetch(editor.dataset.preview, {
                method: "POST",
                signal: request.signal,
                body: new URLSearchParams({
                    csrfmiddlewaretoken:
                        field.form.elements.csrfmiddlewaretoken.value,
                    audience_id: field.dataset.audience || "",
                    rules: field.value,
                    username: username.value.trim(),
                    search: search.value.trim(),
                }),
            });
            const data = await response.json();
            if (request.signal.aborted) return;
            if (!response.ok) {
                results.textContent =
                    data.error || "Unable to preview this audience.";
                return;
            }
            results.replaceChildren(
                element(
                    "strong",
                    data.total +
                        " matching · " +
                        data.gained +
                        " joining · " +
                        data.lost +
                        " leaving",
                ),
            );
            results.append(
                element(
                    "p",
                    data.sample.length
                        ? "Sample members · " + data.sample.join(", ")
                        : "No matching usernames.",
                ),
            );
            results.append(
                element(
                    "p",
                    data.refreshed_at
                        ? "Statistics updated " +
                              new Date(data.refreshed_at).toLocaleString()
                        : "Statistics have not been refreshed yet.",
                    "help",
                ),
            );
            if (username.value.trim()) {
                results.append(element("strong", username.value.trim()));
                results.append(
                    data.found
                        ? explain(data.explanation)
                        : " — Active account not found.",
                );
            }
        } catch (error) {
            if (!request.signal.aborted)
                results.textContent = "Could not load the preview. Try again.";
        } finally {
            if (!request.signal.aborted) preview.disabled = false;
        }
    }

    rules.append(group(root, false));
    changed();
    preview.addEventListener("click", runPreview);
    for (const control of [search, username]) {
        control.addEventListener("input", clearPreview);
        control.addEventListener("keydown", (event) => {
            if (event.key === "Enter") {
                event.preventDefault();
                runPreview();
            }
        });
    }
});
