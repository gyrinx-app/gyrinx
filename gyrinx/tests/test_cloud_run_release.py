from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from django.core.management import CommandError
from django.db import connection

from gyrinx.site.management.commands.release_database import release_lock
from scripts import cloud_run_release as release


def test_cloud_build_gates_publication():
    config = yaml.safe_load(Path("cloudbuild.yaml").read_text())
    steps = {s["id"]: s for s in config["steps"]}
    assert list(steps) == ["Notify Start", "Build", "Push", "Deploy", "Notify Deploy"]
    assert steps["Push"]["args"][-1].endswith(":build-$BUILD_ID")
    assert "images" not in config
    deploy = steps["Deploy"]
    assert deploy["entrypoint"] == "bash"
    assert "basic.python_location" in deploy["args"][1]
    assert deploy["args"][3] == "scripts/cloud_run_release.py"
    assert (
        "--update-secrets=FEEDBACK_SLACK_WEBHOOK_URL=gyrinx-feedback-slack-webhook-url:1"
        in deploy["args"]
    )
    assert steps["Notify Deploy"]["waitFor"] == ["Deploy"]
    entrypoint = Path("docker/entrypoint.sh").read_text()
    assert (
        "manage migrate" not in entrypoint
        and "manage ensuresuperuser" not in entrypoint
    )


@pytest.mark.django_db(transaction=True)
def test_release_lock_excludes_a_second_session_and_cleans_up():
    import psycopg

    database = connection.settings_dict["NAME"]
    with psycopg.connect(**connection.get_connection_params()) as other:
        with release_lock(database):
            assert not other.execute(
                "SELECT pg_try_advisory_lock(hashtext('gyrinx.release_database'))"
            ).fetchone()[0]
        with pytest.raises(CommandError, match="Unexpected database"):
            with release_lock("not-the-target"):
                pytest.fail("wrong database accepted")
        assert other.execute(
            "SELECT pg_try_advisory_lock(hashtext('gyrinx.release_database'))"
        ).fetchone()[0]
        other.execute("SELECT pg_advisory_unlock(hashtext('gyrinx.release_database'))")


def test_lock_writes_are_conditional(monkeypatch):
    state = release.ReleaseState("gs://test/state")
    mock = Mock(side_effect=["19", '{"phase":"idle"}', "", "20", '{"phase":"claimed"}'])
    monkeypatch.setattr(release, "cli", mock)
    state.read()
    state.write({"phase": "claimed"})
    assert "gs://test/state#19" in mock.call_args_list[1].args
    assert "--if-generation-match=19" in mock.call_args_list[2].args


@pytest.mark.parametrize(
    "failure", ["migration", "digest", "ready", "cold", "traffic", "tags", None]
)
@pytest.mark.parametrize(
    "service, mode",
    [("web", "check"), ("gyrinx", "apply"), ("web", "apply"), ("gyrinx", "check")],
)
def test_release_sequence(monkeypatch, failure, service, mode):
    revision = service + "-b123"
    lock = Mock()
    phases = []
    lock.write.side_effect = lambda value: phases.append(value["phase"])
    image = "repo@sha256:abcd"
    state = {
        "revision": "old",
        "mode": mode,
        "database": "app",
        "instance": "db",
        "job_account": "job",
        "image": image,
    }
    routes = ["old"]
    writes = []

    def mock_run(*args):
        kind, action = args[1:3]

        def ready(test, kind="Ready"):
            return [{"type": kind, "status": str(test)}]

        if action == "describe" and kind == "services":
            return {
                "status": {
                    "traffic": [{"percent": 100, "revisionName": routes[0]}]
                    + (
                        [{"tag": "preflight", "revisionName": revision}]
                        if ("services", "update") in writes
                        and ("services", "update-traffic") not in writes
                        else []
                    ),
                    "conditions": ready(True),
                    "latestReadyRevisionName": routes[0],
                },
                "spec": {"template": {"spec": {"serviceAccountName": "web"}}},
            }
        if action == "describe" and kind == "jobs":
            return {}
        if action == "describe" and kind == "revisions":
            return {
                "status": {
                    "imageDigest": image,
                    "conditions": ready(failure != "ready")
                    + ready(failure != "cold", "ContainerHealthy"),
                }
            }
        writes.append((kind, action))
        if action == "execute":
            assert "--wait" in args
            cmd = next(v for v in args if v.startswith("--args="))[7:].split(",")
            assert "--mode=" + mode in cmd
            app = {
                "args": cmd,
                "image": image if failure != "digest" else "other",
                "env": [{"name": "RELEASE_BUILD", "value": "123"}],
            }
            return {
                "status": {
                    "conditions": ready(failure != "migration", "Completed"),
                    "succeededCount": 1,
                },
                "metadata": {"name": "execution"},
                "spec": {"template": {"spec": {"containers": [app]}}},
            }
        if action == "update-traffic":
            assert f"--to-revisions={revision}=100" in args
            if failure != "traffic":
                routes[0] = revision
        else:
            assert "--image=" + image in args
            enabled = kind == "services" and service == "gyrinx" and mode == "apply"
            assert ("AUDIENCE_WRITES_ENABLED=true" in " ".join(args)) == enabled
            assert ("FLATPAGE_EDITOR_ENABLED=true" in " ".join(args)) == enabled
            assert ("CHANGELOG_EDITOR_ENABLED=true" in " ".join(args)) == enabled
            if kind == "services":
                assert "--no-traffic" in args and "--tag=preflight" in args

    monkeypatch.setattr(release, "describe", mock_run)
    monkeypatch.setattr(release, "check_job", Mock())
    tags = Mock(side_effect=RuntimeError if failure == "tags" else None)
    monkeypatch.setattr(release, "cli", tags)

    def deploy():
        release.run_release(
            service, "job", "region", "123", "sha", image, state, lock, []
        )

    if failure:
        with pytest.raises(RuntimeError):
            deploy()
        assert "idle" not in phases
        if failure in ("migration", "digest"):
            assert ("services", "update") not in writes
        if failure in ("migration", "digest", "ready", "cold"):
            assert ("services", "update-traffic") not in writes
        if failure != "tags":
            tags.assert_not_called()
    else:
        deploy()
        assert phases[-1] == "idle"
        assert tags.call_count == 2
        assert routes == [revision]


def test_job_checks_execution_template_and_secret_bindings():
    from copy import deepcopy

    env = [
        {"name": k, "value": v}
        for k, v in {
            "DB_HOST": "/cloudsql/db",
            "DB_NAME": "app",
            "DJANGO_SUPERUSER_USERNAME": "admin",
            "DJANGO_SUPERUSER_EMAIL": "admin@example.invalid",
            "DJANGO_SETTINGS_MODULE": "gyrinx.settings_release",
        }.items()
    ]
    env += [
        {"name": k, "valueFrom": {"secretKeyRef": {"name": k, "key": "1"}}}
        for k in ("DB_CONFIG", "SECRET_KEY", "DJANGO_SUPERUSER_PASSWORD")
    ]
    app = {
        "command": ["manage"],
        "args": ["migrate", "--check"],
        "image": "digest",
        "env": env,
    }
    metadata = {"annotations": {"run.googleapis.com/cloudsql-instances": "db"}}
    spec = {
        "maxRetries": 0,
        "timeoutSeconds": "600",
        "serviceAccountName": "job",
        "containers": [app],
    }
    job = {
        "spec": {
            "template": {
                "metadata": metadata,
                "spec": {"taskCount": 1, "parallelism": 1, "template": {"spec": spec}},
            }
        }
    }
    web = deepcopy({"metadata": metadata, "spec": {"containers": [app]}})
    release.environment(release.container(web))["DJANGO_SETTINGS_MODULE"]["value"] = (
        "gyrinx.settings_prod"
    )
    state = {
        "image": "digest",
        "job_account": "job",
        "database": "app",
        "instance": "db",
    }
    release.check_job(job, web, state)
    metadata["annotations"]["run.googleapis.com/cloudsql-instances"] = "other"
    with pytest.raises(RuntimeError, match="attachment"):
        release.check_job(job, web, state)
    metadata["annotations"]["run.googleapis.com/cloudsql-instances"] = "db"
    release.environment(app)["DB_CONFIG"]["valueFrom"]["secretKeyRef"]["key"] = "2"
    with pytest.raises(RuntimeError, match="DB_CONFIG"):
        release.check_job(job, web, state)


def test_stale_candidate_cannot_claim(monkeypatch):

    lock = release.ReleaseState("gs://test/state")
    lock.read = Mock(
        return_value={"phase": "idle", "commit": "a" * 40, "mode": "check"}
    )
    lock.write = Mock()
    monkeypatch.setattr(release, "github", Mock(return_value={"sha": "newer"}))
    with pytest.raises(RuntimeError, match="main HEAD"):
        lock.acquire("build", "b" * 40, "image")
    lock.write.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_release_lock_is_free_before_its_session_closes(monkeypatch):
    import psycopg
    from django.db.utils import DataError

    database = connection.settings_dict["NAME"]
    held_at_close = {}
    release_session = {}
    real_close = psycopg.Connection.close

    def close(self):
        # Socket close returns before the backend drops session locks, so the
        # lock has to be gone before close runs.
        if (
            release_session.get("session") is self
            and "held" not in held_at_close
            and not self.closed
        ):
            with psycopg.connect(**connection.get_connection_params()) as probe:
                acquired = probe.execute(
                    "SELECT pg_try_advisory_lock(hashtext('gyrinx.release_database'))"
                ).fetchone()[0]
                if acquired:
                    probe.execute(
                        "SELECT pg_advisory_unlock(hashtext('gyrinx.release_database'))"
                    )
                held_at_close["held"] = not acquired
        return real_close(self)

    monkeypatch.setattr(psycopg.Connection, "close", close)

    def hold(abort_statement):
        with release_lock(database):
            release_session["session"] = connection.connection
            if abort_statement:
                connection.set_autocommit(False)
                with pytest.raises(DataError):
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT 1/0")
        assert held_at_close["held"] is False
        held_at_close.clear()
        release_session.clear()

    hold(False)
    hold(True)


@pytest.mark.django_db(transaction=True)
def test_release_rejects_session_replacement():
    with pytest.raises(CommandError, match="Lost the release lock"):
        with release_lock(connection.settings_dict["NAME"]):
            connection.close()
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")


@pytest.fixture
def release_command(monkeypatch):
    from gyrinx.site.management.commands import release_database as command

    monkeypatch.setattr(
        command,
        "settings",
        Mock(
            SETTINGS_MODULE="gyrinx.settings_release",
            DB_CONFIG={"user": "user", "password": "local"},
        ),
    )
    for key in (
        "DJANGO_SUPERUSER_USERNAME",
        "DJANGO_SUPERUSER_EMAIL",
        "DJANGO_SUPERUSER_PASSWORD",
        "SECRET_KEY",
        "DB_CONFIG",
    ):
        monkeypatch.setenv(key, "local")
    return command


@pytest.mark.django_db(transaction=True)
def test_check_mode_refuses_pending_migrations_without_writing(
    monkeypatch, release_command
):
    command = release_command
    stub = Mock()
    monkeypatch.setattr(command, "pending_migrations", lambda: [("pending", False)])
    monkeypatch.setattr(command, "call_command", stub)
    with pytest.raises(CommandError, match="Schema freeze"):
        command.Command().handle(
            mode="check",
            database_name=connection.settings_dict["NAME"],
            database_host=connection.settings_dict["HOST"],
        )
    stub.assert_not_called()


def test_release_refuses_busy_record(monkeypatch):
    lock = release.ReleaseState("gs://test/state")
    lock.read = Mock(return_value={"phase": "migrating"})
    lock.write = Mock()
    monkeypatch.setattr(release.time, "sleep", Mock())
    with pytest.raises(RuntimeError, match="busy"):
        lock.acquire("new-build", "b" * 40, "image")
    lock.write.assert_not_called()


def test_current_candidate_must_include_deployed_commit(monkeypatch):
    monkeypatch.setattr(
        release, "github", Mock(side_effect=[{"sha": "b" * 40}, {"status": "diverged"}])
    )
    with pytest.raises(RuntimeError, match="descendant"):
        release.check_commit("a" * 40, "b" * 40)


@pytest.mark.parametrize(
    "traffic",
    [
        [
            {"revisionName": "old", "percent": 99},
            {"revisionName": "candidate", "percent": 1, "tag": "preflight"},
        ],
        [
            {"revisionName": "old", "percent": 100},
            {"revisionName": "other", "tag": "preflight"},
        ],
        [{"revisionName": "old", "percent": 100}],
    ],
)
def test_preflight_rejects_split_or_wrong_tag(traffic):
    with pytest.raises(RuntimeError):
        release.serving({"status": {"traffic": traffic}}, "candidate")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("pending", [True, False])
def test_apply_rechecks_schema_before_bootstrap(monkeypatch, pending, release_command):
    command = release_command
    history = Mock(
        side_effect=[[("change", False)], [("pending", False)] if pending else []]
    )
    execute = Mock()
    monkeypatch.setattr(command, "pending_migrations", history)
    monkeypatch.setattr(command, "call_command", execute)
    monkeypatch.setattr(command, "check_admin", Mock())

    def run():
        command.Command().handle(
            mode="apply",
            database_name=connection.settings_dict["NAME"],
            database_host=connection.settings_dict["HOST"],
        )

    if pending:
        with pytest.raises(CommandError, match="remain"):
            run()
        assert execute.call_count == 1
    else:
        run()
        assert execute.call_count == 2
        assert execute.call_args_list[1].args == ("ensuresuperuser",)
    assert execute.call_args_list[0].args == ("migrate",)
    assert history.call_count == 2


@pytest.mark.django_db
def test_release_admin_requires_active_staff_superuser():
    from django.contrib.auth.models import User

    from gyrinx.site.management.commands.release_database import check_admin

    login = "agent-release"
    check_admin(login, required=False)
    with pytest.raises(CommandError, match="missing"):
        check_admin(login, required=True)
    account = User.objects.create(username=login, is_staff=True, is_superuser=True)
    check_admin(login, required=True)
    for privilege in ("is_active", "is_staff", "is_superuser"):
        User.objects.filter(pk=account.pk).update(**{privilege: False})
        with pytest.raises(CommandError, match="privileges"):
            check_admin(login, required=False)
        User.objects.filter(pk=account.pk).update(**{privilege: True})
