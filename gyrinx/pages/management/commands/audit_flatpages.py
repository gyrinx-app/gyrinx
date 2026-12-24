import json

from django.core.management.base import BaseCommand

from gyrinx.pages.compatibility import report


class Command(BaseCommand):
    help = "Report flat page body compatibility as JSON without writing any pages."

    def handle(self, *args, **options):
        return json.dumps(report(), indent=2)
