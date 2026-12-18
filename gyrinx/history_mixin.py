"""Explicit attribution and bulk-write helpers for models with SimpleHistory."""

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from django.db import models

if TYPE_CHECKING:
    from django.contrib.auth.base_user import AbstractBaseUser
    from django.contrib.auth.models import AnonymousUser


class _HistoryRecord(Protocol):
    history_user: object
    history_date: object

    def save(self, *args: object, **kwargs: object) -> None: ...


class _HistoryQuery(Protocol):
    def first(self) -> _HistoryRecord | None: ...


@runtime_checkable
class _HistoryManager(Protocol):
    """The manager ``HistoricalRecords`` installs. Not declared on this mixin."""

    def first(self) -> _HistoryRecord | None: ...

    def filter(self, *args: object, **kwargs: object) -> _HistoryQuery: ...


def _history(model: object) -> _HistoryManager:
    history = getattr(model, "history", None)
    if not isinstance(history, _HistoryManager):
        raise AttributeError("history")
    return history


class HistoryMixin(models.Model):
    """Helpers for models that declare their own HistoricalRecords field.

    This abstract mixin does not install history tracking itself.
    """

    if TYPE_CHECKING:
        # simple_history reads this on the instance in ``get_history_user``.
        # It is not a model field.
        _history_user: AbstractBaseUser | AnonymousUser | None

    class Meta:
        abstract = True

    def save_with_user(self, user=None, **kwargs):
        """Save, then fill an unattributed latest history record with the acting user.

        Default to the model's owner when no user is supplied.
        """
        if user is None and hasattr(self, "owner") and self.owner:
            user = self.owner

        super().save(**kwargs)

        history = getattr(self, "history", None)
        if user and isinstance(history, _HistoryManager):
            history_record = history.first()
            if history_record and not history_record.history_user:
                history_record.history_user = user
                history_record.save()

    def get_history_diff(self, history_record=None):
        """Return changed fields as {name: (old, new)}, excluding only
        id, created and modified.

        Default to the latest history record. Without a previous record, compare
        all included fields against None.
        """
        history = _history(self)
        if history_record is None:
            history_record = history.first()

        if not history_record:
            return {}

        previous = history.filter(history_date__lt=history_record.history_date).first()

        if not previous:
            diff = {}
            for field in self._meta.fields:
                if field.name not in ["id", "created", "modified"]:
                    diff[field.name] = (None, getattr(history_record, field.name))
            return diff

        diff = {}
        for field in self._meta.fields:
            if field.name not in ["id", "created", "modified"]:
                old_value = getattr(previous, field.name)
                new_value = getattr(history_record, field.name)
                if old_value != new_value:
                    diff[field.name] = (old_value, new_value)

        return diff

    @classmethod
    def bulk_create_with_history(cls, objs, user=None, **kwargs):
        """Use SimpleHistory's bulk creation when the model has history, otherwise ordinary bulk_create.

        Set each object's history user from the supplied user or its owner.
        """
        from simple_history.utils import bulk_create_with_history

        if hasattr(cls, "history"):
            for obj in objs:
                history_user = user
                if history_user is None and hasattr(obj, "owner") and obj.owner:
                    history_user = obj.owner

                if history_user:
                    obj._history_user = history_user

            return bulk_create_with_history(objs, cls, **kwargs)
        else:
            return cls.objects.bulk_create(objs, **kwargs)

    @classmethod
    def bulk_update_with_history(cls, objs, fields, user=None, **kwargs):
        """Use SimpleHistory's bulk update when the model has history, otherwise ordinary bulk_update.

        Apply the supplied user to each object before the history-aware update.
        """
        from simple_history.utils import bulk_update_with_history

        if hasattr(cls, "history"):
            if user:
                for obj in objs:
                    obj._history_user = user

            return bulk_update_with_history(objs, cls, fields, **kwargs)
        else:
            return cls.objects.bulk_update(objs, fields, **kwargs)
