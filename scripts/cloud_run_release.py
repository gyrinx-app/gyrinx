"""Cloud Build release step. Uses only the Python standard library and gcloud."""

import json
import os
import re
import shutil
import subprocess  # nosec B404 - Fixed gcloud executable and argument arrays, no shell.
import sys
import time
from http.client import HTTPSConnection


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def cli(*args, data=None):
    executable = shutil.which("gcloud")
    require(executable, "Missing gcloud")
    return subprocess.run(
        [executable, "--quiet", *args],
        check=True,
        text=True,
        input=data,
        stdout=subprocess.PIPE,
    ).stdout.strip()


def describe(*args):
    return json.loads(cli(*args, "--format=json"))


def github(path):
    connection = HTTPSConnection("api.github.com", timeout=20)
    try:
        connection.request(
            "GET",
            "/repos/gyrinx-app/gyrinx/" + path,
            headers={"User-Agent": "gyrinx-release"},
        )
        response = connection.getresponse()
        require(response.status == 200, f"GitHub returned {response.status}")
        return json.load(response)
    finally:
        connection.close()


def check_commit(previous, candidate):
    for sha in (previous, candidate):
        require(re.fullmatch("[0-9a-f]{40}", sha), "Invalid release SHA")
    require(github("commits/main")["sha"] == candidate, "Build is no longer main HEAD")
    if previous != candidate:
        require(
            github(f"compare/{previous}...{candidate}")["status"] == "ahead",
            "Candidate is not a descendant",
        )


class ReleaseState:
    """Never clear ownership on error. The external operation may still be live."""

    def __init__(self, path):
        self.path = path
        self.generation = None

    def read(self):
        self.generation = cli(
            "storage", "objects", "describe", self.path, "--format=value(generation)"
        )
        require(self.generation.isdigit(), "Missing release state generation")
        return json.loads(cli("storage", "cat", f"{self.path}#{self.generation}"))

    def write(self, state):
        cli(
            "storage",
            "cp",
            "-",
            self.path,
            f"--if-generation-match={self.generation}",
            data=json.dumps(state) + "\n",
        )
        require(self.read() == state, "Release state changed unexpectedly")
        print("Release phase:", state["phase"], flush=True)

    def acquire(self, build, commit, image):
        for _ in range(30):
            state = self.read()
            if state["phase"] == "idle":
                break
            time.sleep(10)
        else:
            raise RuntimeError("Release busy. Inspect the owning build and execution.")
        check_commit(state["commit"], commit)
        require(state["mode"] in ("check", "apply"), "Invalid release mode")
        # An abandoned claim must never point responders at the last job.
        state.pop("execution", None)
        state.pop("candidate_revision", None)
        state.update(phase="claimed", build=build, candidate=commit, image=image)
        self.write(state)
        return state


def container(template):
    containers = template["spec"]["containers"]
    require(len(containers) == 1, "Expected a single release container")
    return containers[0]


def environment(spec):
    return {item["name"]: item for item in spec["env"]}


def check_job(job, web, state):
    task = job["spec"]["template"]["spec"]
    template = task["template"]
    spec = template["spec"]
    app = container(template)
    env = environment(app)
    require(
        task["taskCount"] == 1
        and task["parallelism"] == 1
        and spec["maxRetries"] == 0
        and int(spec["timeoutSeconds"]) == 600,
        "Unsafe job retries, task count or timeout",
    )
    require(
        spec["serviceAccountName"] == state["job_account"], "Unexpected job identity"
    )
    require(
        app["command"] == ["manage"]
        and app["args"] == ["migrate", "--check"]
        and app["image"] == state["image"],
        "Unexpected job image or command",
    )
    web_env = environment(container(web))
    for key in (
        "DB_NAME",
        "DB_HOST",
        "DB_CONFIG",
        "DJANGO_SUPERUSER_USERNAME",
        "DJANGO_SUPERUSER_EMAIL",
        "SECRET_KEY",
        "DJANGO_SUPERUSER_PASSWORD",
    ):
        require(web_env[key] == env[key], f"Job and service differ on {key}")
    for key in ("DB_CONFIG", "SECRET_KEY", "DJANGO_SUPERUSER_PASSWORD"):
        require(
            "secretKeyRef" in env[key]["valueFrom"], f"Missing secret binding for {key}"
        )
    require(
        env["DJANGO_SETTINGS_MODULE"]["value"] == "gyrinx.settings_release",
        "Wrong job settings",
    )
    require(
        web_env["DJANGO_SETTINGS_MODULE"]["value"] == "gyrinx.settings_prod",
        "Wrong web settings",
    )
    for t in (job["spec"]["template"], web):
        require(
            t["metadata"]["annotations"]["run.googleapis.com/cloudsql-instances"]
            == state["instance"],
            "Unexpected Cloud SQL attachment",
        )
    require(
        env["DB_HOST"]["value"] == "/cloudsql/" + state["instance"]
        and env["DB_NAME"]["value"] == state["database"],
        "Database target changed",
    )


def serving(service, candidate=None):
    routes = service["status"]["traffic"]
    if candidate:
        tagged = [r for r in routes if r.get("tag") == "preflight"]
        require(
            len(tagged) == 1
            and tagged[0]["revisionName"] == candidate
            and not tagged[0].get("percent"),
            "Candidate tag or allocation changed",
        )
        routes = [r for r in routes if r not in tagged]
    require(
        len(routes) == 1
        and routes[0].get("percent") == 100
        and not routes[0].get("tag"),
        "Unexpected traffic allocation",
    )
    return routes[0]["revisionName"]


def succeeded(resource, kind):
    return any(
        c["type"] == kind and c["status"] == "True"
        for c in resource["status"]["conditions"]
    )


def run_release(service, job, region, build, commit, image, state, lock, flags):
    def run(*args):
        return describe("run", *args, "--region=" + region)

    def current():
        return run("services", "describe", service)

    def record(phase, **info):
        state.update(phase=phase, **info)
        lock.write(state)

    old = state["revision"]
    live = current()
    require(
        serving(live) == old and succeeded(live, "Ready"), "Serving revision drifted"
    )
    require(
        live["status"]["latestReadyRevisionName"]
        == state.get("reviewed_template", old),
        "Unexpected pending rollout",
    )
    web = live["spec"]["template"]
    require(
        web["spec"]["serviceAccountName"] != state["job_account"],
        "Use a dedicated job account",
    )
    args = [
        "release_database",
        "--mode=" + state["mode"],
        "--database-name=" + state["database"],
        "--database-host=/cloudsql/" + state["instance"],
    ]
    record("preparing")
    run(
        "jobs",
        "update",
        job,
        "--image=" + image,
        "--update-env-vars=DJANGO_SETTINGS_MODULE=gyrinx.settings_release,RELEASE_BUILD="
        + build
        + ",RELEASE_COMMIT="
        + commit,
    )
    prepared = run("jobs", "describe", job)
    check_job(prepared, web, state)
    record("migrating")
    execution = run("jobs", "execute", job, "--wait", "--args=" + ",".join(args))
    actual = container(execution["spec"]["template"])
    require(
        succeeded(execution, "Completed")
        and execution["status"]["succeededCount"] == 1
        and actual["image"] == image
        and actual["args"] == args
        and environment(actual)["RELEASE_BUILD"]["value"] == build,
        "Execution result does not match this build",
    )
    suffix = "b" + build.replace("-", "")
    revision = service + "-" + suffix
    record(
        "deploying",
        execution=execution["metadata"]["name"],
        candidate_revision=revision,
    )
    require(serving(current()) == old, "Traffic changed during migration")
    service_env = "GYRINX_VERIFY_DATABASE=1"
    if service == "gyrinx" and state["mode"] == "apply":
        service_env += ",AUDIENCE_WRITES_ENABLED=true,FLATPAGE_EDITOR_ENABLED=true,CHANGELOG_EDITOR_ENABLED=true"
    run(
        "services",
        "update",
        service,
        "--image=" + image,
        "--no-traffic",
        "--tag=preflight",
        "--revision-suffix=" + suffix,
        "--update-env-vars=" + service_env,
        *flags,
    )
    candidate = run("revisions", "describe", revision)
    require(
        succeeded(candidate, "Ready")
        and succeeded(candidate, "ContainerHealthy")
        and candidate["status"]["imageDigest"] == image,
        "Candidate readiness or digest mismatch",
    )
    require(serving(current(), revision) == old, "Traffic changed before promotion")
    record("promoting")
    run(
        "services",
        "update-traffic",
        service,
        "--remove-tags=preflight",
        "--to-revisions=" + revision + "=100",
    )
    promoted = current()
    require(
        serving(promoted) == revision and succeeded(promoted, "Ready"),
        "Failed traffic verification",
    )
    record("publishing")
    for tag in (commit, "latest"):
        cli(
            "artifacts", "docker", "tags", "add", image, image.split("@")[0] + ":" + tag
        )
    state.pop("reviewed_template", None)
    lock.write(
        {
            **state,
            "phase": "idle",
            "commit": commit,
            "revision": revision,
            "previous": old,
        }
    )


def main():
    service, region, build, commit, repository, *flags = sys.argv[1:]
    require(os.environ["BRANCH_NAME"] == "main", "Expected main trigger")
    digest = cli(
        "artifacts",
        "docker",
        "images",
        "describe",
        repository + ":build-" + build,
        "--format=value(image_summary.digest)",
    )
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "Invalid candidate digest")
    image = repository + "@" + digest
    lock = ReleaseState(os.environ["RELEASE_STATE"])
    state = lock.acquire(build, commit, image)
    run_release(
        service, service + "-release", region, build, commit, image, state, lock, flags
    )


if __name__ == "__main__":
    main()
