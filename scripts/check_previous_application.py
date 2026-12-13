"""Run with main's manage shell against Migration Watch's upgraded PostgreSQL."""

from django.db import connection, transaction

from n23.core.models import List
from n26.library.models import (
    ContentPack,
    Counter,
    ModelCheck,
    ProfileType,
    Stat,
    StatlineType,
)


def check_previous_application():
    with transaction.atomic():
        # Select all concrete columns even when replay started with no player data.
        List.objects.first()
        pack = ContentPack.objects.create(
            name="Migration watch", slug="migration-watch"
        )
        shape = StatlineType.objects.create(pack=pack, name="Fighter")
        fighter = ProfileType.objects.create(
            pack=pack, name="Fighter", statline_type=shape
        )
        stat = Stat.objects.create(
            pack=pack, field_name="move", short_name="M", full_name="Move"
        )
        counter = Counter.objects.create(pack=pack, name="XP")
        check = ModelCheck.objects.create(
            pack=pack,
            model_type=fighter,
            stat=stat,
            counter=counter,
            pass_amount=1,
            fail_amount=0,
        )
        check.pass_amount = 2
        check.save(update_fields=["pass_amount"])
        saved = ModelCheck.objects.select_related("counter").get(pk=check.pk)
        if saved.pass_amount != 2 or saved.counter != counter:
            raise RuntimeError("Previous ModelCheck writer and reader disagree.")
        # Rollback would otherwise skip deferred foreign-key checks.
        connection.check_constraints()
        transaction.set_rollback(True)


check_previous_application()
