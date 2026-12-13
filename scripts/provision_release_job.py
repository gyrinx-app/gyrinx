"""Bootstrap a check-only job and release record from a reviewed serving revision."""

import argparse
import json
import re

from scripts.cloud_run_release import (
    cli,
    container,
    describe,
    environment,
    require,
    serving,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (
        "project",
        "region",
        "service",
        "job-account",
        "database",
        "instance",
        "revision",
        "commit",
        "state",
    ):
        parser.add_argument("--" + key, required=True)
    args = parser.parse_args()
    region = ["--project=" + args.project, "--region=" + args.region]
    live = describe("run", "services", "describe", args.service, *region)
    require(
        serving(live) == args.revision == live["status"]["latestReadyRevisionName"],
        "Unexpected revision",
    )
    require(
        re.fullmatch("[a-f0-9]{40}", args.commit)
        and live["metadata"]["labels"]["commit-sha"] == args.commit,
        "Unexpected source SHA",
    )
    web = live["spec"]["template"]
    require(
        web["spec"]["serviceAccountName"] != args.job_account,
        "Use a dedicated job identity",
    )
    env = environment(container(web))
    require(
        env["DB_HOST"]["value"] == "/cloudsql/" + args.instance
        and env["DB_NAME"]["value"] == args.database,
        "Unexpected database target",
    )
    require(
        args.instance.startswith(f"{args.project}:{args.region}:"),
        "Wrong project or region",
    )
    digest = describe("run", "revisions", "describe", args.revision, *region)["status"][
        "imageDigest"
    ]
    values = {
        k: env[k]["value"]
        for k in (
            "DB_NAME",
            "DB_HOST",
            "DJANGO_SUPERUSER_USERNAME",
            "DJANGO_SUPERUSER_EMAIL",
        )
    }
    # The serving image predates settings_release during the initial cutover.
    values["DJANGO_SETTINGS_MODULE"] = "gyrinx.settings_prod"
    require(
        all(v and "|" not in v for v in values.values()), "Unexpected job environment"
    )
    secrets = []
    for key in ("SECRET_KEY", "DB_CONFIG", "DJANGO_SUPERUSER_PASSWORD"):
        ref = env[key]["valueFrom"]["secretKeyRef"]
        secrets.append(f"{key}={ref['name']}:{ref['key']}")
    job = args.service + "-release"
    cli(
        "run",
        "jobs",
        "create",
        job,
        *region,
        "--image=" + digest,
        "--command=manage",
        "--args=migrate,--check",
        "--tasks=1",
        "--parallelism=1",
        "--max-retries=0",
        "--task-timeout=600s",
        "--cpu=1",
        "--memory=1Gi",
        "--service-account=" + args.job_account,
        "--set-cloudsql-instances=" + args.instance,
        "--set-secrets=" + ",".join(secrets),
        "--set-env-vars=^|^" + "|".join(f"{k}={v}" for k, v in values.items()),
    )
    cli("run", "jobs", "execute", job, *region, "--wait")
    seed = {
        "phase": "idle",
        "mode": "check",
        "revision": args.revision,
        "commit": args.commit,
        "job_account": args.job_account,
        "database": args.database,
        "instance": args.instance,
    }
    cli(
        "storage",
        "cp",
        "-",
        args.state,
        "--if-generation-match=0",
        data=json.dumps(seed) + "\n",
    )


if __name__ == "__main__":
    main()
