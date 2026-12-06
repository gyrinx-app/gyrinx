"""New mutation sites cannot spend a different workflow's baseline allowance."""

from collections import Counter

from scripts.check_n26_endpoints import check_growth, route_actions


def test_read_routes_and_unrestricted_callbacks_are_distinguishable():
    assert (
        route_actions("@require_GET\ndef display(request): return facts(request)") == []
    )
    assert route_actions("def page(request): return helper(request)") == [
        "unclassified"
    ]
    assert route_actions(
        "def page(request): return save() if request.method == 'POST' else render()"
    ) == ["write"]


def test_one_route_can_protect_distinct_command_actions():
    assert route_actions("""
@require_http_methods(["GET", "POST"])
def sequence(request):
    data = request.POST
    command = data.get("command")
    if command == "income": return collect()
    if command in {"start", "cancel"}: return change()
""") == ["action=cancel", "action=income", "action=start"]


def test_a_new_route_or_reload_fails_even_when_other_debt_was_removed():
    legacy = Counter({"old#write": 1, "page.ts#save reload": 1})
    current = Counter({"new#write": 1, "page.ts#save reload": 2})
    errors = check_growth(current, legacy, None, {}, {})
    assert "Unregistered (1): new#write" in errors
    assert "Unregistered (1): page.ts#save reload" in errors
    assert any("--prune" in error for error in errors)
    assert check_growth(current, current, legacy, {}, {}) == [
        "Baseline grew against the PR target: new#write",
        "Baseline grew against the PR target: page.ts#save reload",
    ]


def test_an_in_place_command_cannot_be_relabelled_as_navigation():
    before = {"Old name": {"endpoint": "gang#action=income", "success": "in-place"}}
    after = {"New name": {"endpoint": "gang#action=income", "success": "navigate"}}
    assert check_growth(Counter(), Counter(), None, after, before)


def test_a_native_form_and_a_named_test_alone_cannot_register_a_command(monkeypatch):
    from scripts import check_n26_endpoints as checker

    monkeypatch.setattr(checker, "django_test_exists", lambda reference: True)
    route = "page#write"
    native = "Feature.tsx#Page form NativeFormPage native"
    command = "Feature.tsx#save postForm"
    reload = "Feature.tsx#save reload"
    test = "n26/frontend/islands/example/Feature.test.tsx::saves"
    contract = {
        "page": "page",
        "mount": "page.html#example",
        "endpoint": route,
        "success": "in-place",
        "django_test": "server",
        "react_test": test,
        "client_sites": [native],
    }
    routes = {route: "views.page"}
    callers = [native, command, reload]
    contracts = {"Collect": contract}
    _, errors = checker.measure(
        routes, callers, ["page.html#example"], contracts, {test}
    )
    assert any("command submission" in message for message in errors)
    assert any(native in message for message in errors)

    contract["client_sites"] = [command]
    debt, errors = checker.measure(
        routes, callers, ["page.html#example"], contracts, {test}
    )
    assert not errors and debt == Counter({native: 1, reload: 1})
    _, errors = checker.measure(
        routes, callers, ["page.html#example"], contracts, set()
    )
    assert any("missing React test" in message for message in errors)
