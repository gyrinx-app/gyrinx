"""Read editor values and their save generations together."""

from dataclasses import dataclass

from n26.core.models import Gang, Miniature

_EDIT_FIELDS = {"notes": "notes", "lore": "lore", "picture": "image"}


@dataclass(frozen=True)
class EditSnapshot:
    subject: Gang | Miniature
    revisions: dict[str, str]


def edit_version(subject, field):
    """Return the opaque revision for one saved field or editor command."""
    # Earlier tokens counted journal events. Keep those tokens distinct even
    # when their count matches a generation assigned after this migration.
    return f"v2:{subject.edit_versions.get(field, 0)}"


def bump_edit_version(subject, field):
    """Advance the loaded generation in memory and return the new revision."""
    versions = subject.edit_versions
    subject.edit_versions = {**versions, field: versions.get(field, 0) + 1}
    return edit_version(subject, field)


def confirm_edit_version(subject, section, expected):
    """Under the gang lock, prevent a delayed request from using a checked version."""
    field = _EDIT_FIELDS.get(section, section)
    current = edit_version(subject, field)
    unchanged = expected == current
    if unchanged:
        current = bump_edit_version(subject, field)
        subject.save(update_fields=["edit_versions"])
    return unchanged, current


def edit_snapshot(gang, *, miniature=None):
    """Read saved values and matching per-field generations in one statement."""
    subject = miniature if miniature is not None else gang
    saved = (
        type(subject)
        ._base_manager.only(*_EDIT_FIELDS.values(), "edit_versions")
        .get(pk=subject.pk)
    )
    revisions = {
        name: edit_version(saved, field) for name, field in _EDIT_FIELDS.items()
    }
    return EditSnapshot(saved, revisions)
