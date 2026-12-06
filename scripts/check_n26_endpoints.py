"""Check N26 player workflow endpoints. Run from the repository root with -m."""

import argparse
import ast
import inspect
import json
import os
import shutil
import subprocess  # nosec B404 - Fixed git and Node argument lists without a shell.
import textwrap
from collections import Counter
from pathlib import Path

from django.urls import URLResolver

TOOLING = Path("n26/frontend/tooling")
BASELINE = TOOLING / "endpoint-baseline.json"
CONTRACTS = TOOLING / "endpoint-contracts.json"
SAFE = {"GET", "HEAD", "OPTIONS"}


def command_selector(node, post_names):
    """Common dispatcher spelling: request.POST.get("command") or ["action"]."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == "get" and node.args:
            owner, key = node.func.value, node.args[0]
        else:
            return False
    elif isinstance(node, ast.Subscript):
        owner, key = node.value, node.slice
    else:
        return False
    return (
        (
            isinstance(owner, ast.Attribute)
            and owner.attr == "POST"
            or isinstance(owner, ast.Name)
            and owner.id in post_names
        )
        and isinstance(key, ast.Constant)
        and key.value in {"command", "action"}
    )


def route_actions(source):
    """Fail closed on unrestricted callbacks, including views delegating their POST."""
    view = ast.parse(source).body[0]
    writes = False
    for decorator in view.decorator_list:
        name = ast.unparse(decorator)
        if name in {"require_GET", "require_safe"}:
            return []
        if name == "require_POST":
            writes = True
        if (
            isinstance(decorator, ast.Call)
            and ast.unparse(decorator.func) == "require_http_methods"
        ):
            try:
                methods = set(ast.literal_eval(decorator.args[0]))
            except ValueError, TypeError:
                continue
            if methods <= SAFE:
                return []
            writes = True
    nodes = list(ast.walk(view))
    post_names = {
        target.id
        for node in nodes
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "POST"
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    selectors = {
        target.id
        for node in nodes
        if isinstance(node, ast.Assign) and command_selector(node.value, post_names)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    actions = set()
    for node in nodes:
        if isinstance(node, ast.Attribute) and node.attr in {"POST", "body"}:
            writes = True
        if isinstance(node, ast.Compare) and len(node.comparators) == 1:
            if isinstance(node.left, ast.Attribute) and node.left.attr == "method":
                writes |= any(
                    isinstance(v, ast.Constant)
                    and v.value in {"POST", "PUT", "PATCH", "DELETE"}
                    for v in ast.walk(node.comparators[0])
                )
            if command_selector(node.left, post_names) or (
                isinstance(node.left, ast.Name) and node.left.id in selectors
            ):
                right = node.comparators[0]
                values = (
                    right.elts
                    if isinstance(right, (ast.Tuple, ast.List, ast.Set))
                    else [right]
                )
                actions.update(
                    v.value
                    for v in values
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)
                )
    return [f"action={value}" for value in sorted(actions)] or [
        "write" if writes else "unclassified"
    ]


def callback_actions(callback, seen=frozenset()):
    # Some routes forward the request to a shared HTTP adapter (e.g. both Equip
    # hosts). Inspect direct returns of those adapters, without running a view.
    if callback in seen:
        return []
    source = textwrap.dedent(inspect.getsource(callback))
    actions = route_actions(source)
    if not actions:
        return []
    forwarded = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Return) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        if (
            not call.args
            or not isinstance(call.args[0], ast.Name)
            or call.args[0].id != "request"
        ):
            continue
        target = (
            callback.__globals__.get(call.func.id)
            if isinstance(call.func, ast.Name)
            else None
        )
        if inspect.isfunction(target) and target.__module__.startswith(
            "n26.core.views."
        ):
            forwarded.update(
                callback_actions(inspect.unwrap(target), seen | {callback})
            )
    named = (set(actions) | forwarded) - {"unclassified", "write"}
    if named:
        return sorted(named)
    return ["write"] if "write" in [*actions, *forwarded] else actions


def route_sites(patterns, prefix=""):
    for pattern in patterns:
        path = prefix + str(pattern.pattern)
        if path.startswith(("design/", "authoring/")) or path == "preview/":
            continue
        if isinstance(pattern, URLResolver):
            yield from route_sites(pattern.url_patterns, path)
            continue
        route = pattern.name or path
        callback = inspect.unwrap(pattern.callback)
        for action in callback_actions(callback) or ["read"]:
            yield f"{route}#{action}", f"{callback.__module__}.{callback.__name__}"


def django_test_exists(reference):
    path, _, name = reference.partition("::")
    file = Path(path)
    if not name or not file.is_file():
        return False
    source = file.read_text()
    if not file.name.startswith("test_") or file.suffix != ".py":
        return False
    body = ast.parse(source).body
    for part in name.split("::"):
        found = next(
            (node for node in body if getattr(node, "name", None) == part), None
        )
        if not isinstance(found, (ast.FunctionDef, ast.ClassDef)):
            return False
        body = found.body
    return (
        part.startswith("test_")
        and isinstance(found, ast.FunctionDef)
        and any(arg.arg == "endpoint_result" for arg in found.args.args)
    )


def measure(routes, callers, mounts, contracts, react_tests):
    sites = Counter({route: 1 for route in routes if not route.endswith("#read")})
    sites.update(callers)
    sites.update(mounts)
    covered = set()
    errors = []
    page_names = {site.partition("#")[0] for site in routes}
    for task, contract in contracts.items():
        endpoint = contract["endpoint"]
        page = contract["page"]
        if page not in page_names:
            errors.append(f"{task}: unknown page {page}")
        if endpoint not in routes or endpoint.endswith(("#unclassified", "#read")):
            errors.append(f"{task}: expected a Django write endpoint at {endpoint}")
        if contract["success"] not in {"in-place", "navigate"}:
            errors.append(f"{task}: declare in-place or navigate success")
        if not django_test_exists(contract["django_test"]):
            errors.append(
                f"{task}: Django test must exist and use endpoint_result: {contract['django_test']}"
            )
        if contract["react_test"] not in react_tests:
            errors.append(f"{task}: missing React test {contract['react_test']}")
        mount = contract["mount"]
        if mount not in mounts:
            errors.append(f"{task}: missing React mount {mount}")
        island = mount.partition("#")[2]
        if not contract["react_test"].startswith(f"n26/frontend/islands/{island}/"):
            errors.append(
                f"{task}: exercise the mounted {island} workflow in the React test"
            )
        clients = contract["client_sites"]
        if not any(
            site.endswith((" postForm", " useWorkflowForm", " fetch write"))
            for site in clients
        ):
            errors.append(f"{task}: identify the React command submission site")
        for route in contract.get("native_routes", []):
            if route not in routes or route.partition("#")[0] != page:
                errors.append(
                    f"{task}: native adapter must belong to the workflow page: {route}"
                )
        for recovery in contract.get("recovery_sites", []):
            site = recovery["site"]
            if (
                not site.endswith(" reload")
                or site not in callers
                or recovery["react_test"] == contract["react_test"]
                or recovery["react_test"] not in react_tests
            ):
                errors.append(
                    f"{task}: recovery reload requires its own React test: {site}"
                )
            covered.add(site)
        for client in clients:
            if client not in callers or client.endswith(
                (" reload", " native", "native form.method")
            ):
                errors.append(f"{task}: expected a submission site: {client}")
        for site in [endpoint, mount, *contract.get("native_routes", []), *clients]:
            if site not in sites:
                errors.append(f"{task}: missing site {site}")
            covered.add(site)
    # Multiple actions can share one site. Additional occurrences still count.
    return sites - Counter(covered), errors


def previous_file(git, base, path):
    tracked = subprocess.check_output(
        [git, "ls-tree", "--name-only", base, "--", str(path)], text=True
    )
    if not tracked.strip():
        return None
    return json.loads(subprocess.check_output([git, "show", f"{base}:{path}"]))


def check_growth(debt, baseline, previous, contracts, prior_contracts):
    errors = []
    for site, count in (debt - baseline).items():
        errors.append(f"Unregistered ({count}): {site}")
    if baseline - debt:
        errors.append("Removed sites remain in the baseline. Run with --prune.")
    if previous is not None:
        for site in baseline - previous:
            errors.append(f"Baseline grew against the PR target: {site}")
    inline = {c["endpoint"] for c in contracts.values() if c["success"] == "in-place"}
    endpoints = {c["endpoint"] for c in contracts.values()}
    for task, contract in prior_contracts.items():
        if contract["success"] == "in-place" and (
            contracts.get(task, {}).get("success") == "navigate"
            or contract["endpoint"] in endpoints - inline
        ):
            errors.append(f"{task}: in-place completion regressed to navigation")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--prune", action="store_true")
    parser.add_argument(
        "--base",
        default=os.environ.get("N26_ENDPOINT_BASE_SHA"),
        help="PR target commit",
    )
    args = parser.parse_args()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "gyrinx.settings_dev")
    import django

    django.setup()
    from n26.urls import urlpatterns

    node = shutil.which("node")
    if node is None:
        parser.error("Node is required to inspect React sources.")
    routes = dict(route_sites(urlpatterns))
    frontend = json.loads(
        subprocess.check_output([node, "scripts/n26_endpoint_sites.mjs"])
    )
    contracts = json.loads(CONTRACTS.read_text())
    callers = frontend["sites"]
    debt, errors = measure(
        routes, callers, frontend["mounts"], contracts, frontend["tests"]
    )
    if args.report:
        print(
            json.dumps(
                {
                    "actions": contracts,
                    "handlers": routes,
                    "unregistered": dict(sorted(debt.items())),
                    "errors": errors,
                },
                indent=2,
            )
        )
        if errors:
            raise SystemExit(1)
        return
    baseline = Counter(json.loads(BASELINE.read_text()))
    previous = prior_contracts = None
    if args.base:
        git = shutil.which("git")
        if git is None:
            parser.error("Git is required for comparison with the PR target.")
        base = subprocess.check_output(
            [
                git,
                "rev-parse",
                "--verify",
                "--end-of-options",
                f"{args.base}^{{commit}}",
            ],
            text=True,
        ).strip()
        previous = previous_file(git, base, BASELINE)
        prior_contracts = previous_file(git, base, CONTRACTS)
    candidate = baseline & debt if args.prune else baseline
    errors += check_growth(
        debt,
        candidate,
        Counter(previous) if previous is not None else None,
        contracts,
        prior_contracts or {},
    )
    if errors:
        raise SystemExit("\n".join(errors))
    if args.prune:
        BASELINE.write_text(
            json.dumps(dict(sorted(candidate.items())), indent=2) + "\n"
        )
    print(
        f"{len(contracts)} registered actions, {len(routes)} route entries, {len(callers)} client sites, {sum(debt.values())} unregistered entries."
    )


if __name__ == "__main__":
    main()
