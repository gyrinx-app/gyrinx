from n26.library.models import BuiltInAction


def trading_post_visit_relevant(gang):
    return not BuiltInAction.objects.filter(
        key=BuiltInAction.Key.TRADING_POST_VISIT,
        excluded_gang_types=gang.gang_type_id,
    ).exists()
