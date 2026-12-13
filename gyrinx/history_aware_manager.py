"""Manager and queryset helpers for explicit history attribution."""

from django.db import models


class HistoryAwareQuerySet[ModelT: models.Model](models.QuerySet[ModelT]):
    """Queryset helpers for explicit update and deletion attribution."""

    def update_with_user(self, user=None, **kwargs) -> int:
        """Update matching records; resave history-enabled instances when given a user."""
        objects_to_update = list(self.all())

        count = super().update(**kwargs)

        if user and objects_to_update:
            for obj in objects_to_update:
                obj.refresh_from_db()
                _stamp_history_user(obj, user)

        return count

    def delete_with_user(self, user=None) -> tuple[int, dict[str, int]]:
        """Delete matching records after setting _history_user on the loaded instances."""
        objects_to_delete = list(self.all())

        if user and objects_to_delete:
            for obj in objects_to_delete:
                if getattr(obj, "history", None) is not None:
                    setattr(obj, "_history_user", user)  # noqa: B010

        return super().delete()


class HistoryAwareManager[
    ModelT: models.Model,
    QueryT: HistoryAwareQuerySet = HistoryAwareQuerySet[ModelT],
](models.Manager[ModelT, QueryT]):
    """Create and update records with explicit history attribution when supported.

    ``QueryT`` is the queryset ``filter`` returns. It has to be a
    ``HistoryAwareQuerySet`` so ``delete_with_user`` stays visible. A subclass
    passes its own queryset when that queryset extends this one.
    """

    _queryset_class = HistoryAwareQuerySet

    def create_with_user(self, user=None, **kwargs) -> ModelT:
        """Create a record through save_with_user when available, otherwise save normally.

        Default the acting user to the owner. Plain saves have no explicit
        attribution override here.
        """
        obj = self.model(**kwargs)

        if user is None:
            owner = getattr(obj, "owner", None)
            if owner:
                user = owner

        save_with_user = getattr(obj, "save_with_user", None)
        if callable(save_with_user):
            save_with_user(user=user)
        else:
            obj.save()

        return obj

    def bulk_create_with_history(self, objs, user=None, **kwargs) -> list[ModelT]:
        """Delegate to the model's history-aware bulk creation, or use ordinary bulk_create."""
        bulk_create_with_history = getattr(self.model, "bulk_create_with_history", None)
        if callable(bulk_create_with_history):
            return bulk_create_with_history(objs, user=user, **kwargs)

        return super().bulk_create(objs, **kwargs)

    def update_with_user(self, user=None, **kwargs) -> int:
        """Update matching records; resave history-enabled instances when given a user."""
        objects_to_update = list(self.all())

        count = super().update(**kwargs)

        if user and objects_to_update:
            for obj in objects_to_update:
                obj.refresh_from_db()
                _stamp_history_user(obj, user)

        return count

    def delete_with_user(self, user=None) -> tuple[int, dict[str, int]]:
        return self.get_queryset().delete_with_user(user)


def _stamp_history_user(obj: object, user: object) -> None:
    """Resave ``obj`` and attribute its newest history row to ``user``."""
    history = getattr(obj, "history", None)
    first = getattr(history, "first", None)
    if not callable(first):
        return
    save = getattr(obj, "save", None)
    if not callable(save):
        return
    save()
    history_record = first()
    if history_record and not getattr(history_record, "history_user", None):
        history_record.history_user = user
        record_save = getattr(history_record, "save", None)
        if callable(record_save):
            record_save()
