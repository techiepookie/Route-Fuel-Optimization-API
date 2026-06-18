from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from route_planner.data.fuel_import import import_fuel_stations
from route_planner.models import FuelStation


class Command(BaseCommand):
    help = "Import fuel station data from the OPIS CSV into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Delete existing data and re-import from CSV.",
        )

    def handle(self, *args, **options):
        if options["force"]:
            count, _ = FuelStation.objects.all().delete()
            self.stdout.write(self.style.WARNING(f"Deleted {count} existing stations."))

        try:
            total = import_fuel_stations(settings.FUEL_CSV_PATH)
        except FileNotFoundError as exc:
            raise CommandError(str(exc)) from exc

        geocoded = FuelStation.objects.filter(latitude__isnull=False).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Success: {total} stations loaded — {geocoded} geocoded, "
                f"{total - geocoded} without coordinates"
            )
        )
