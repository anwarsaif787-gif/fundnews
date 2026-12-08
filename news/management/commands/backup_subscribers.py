import csv
import sys
from django.core.management.base import BaseCommand
from news.models import Subscriber


class Command(BaseCommand):
    help = "Export all subscriber emails to a CSV file as a backup."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default="subscribers_backup.csv",
            help="Output file path (default: subscribers_backup.csv)",
        )
        parser.add_argument(
            "--stdout",
            action="store_true",
            help="Print emails to terminal instead of writing to file",
        )

    def handle(self, *args, **options):
        emails = list(
            Subscriber.objects.order_by("email").values_list("email", flat=True)
        )
        file_path = options["file"]
        use_stdout = options["stdout"]

        if use_stdout:
            writer = csv.writer(sys.stdout)
            writer.writerow(["email"])
            for email in emails:
                writer.writerow([email])
            self.stdout.write(f"\nTotal subscribers: {len(emails)}")
            return

        with open(file_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["email"])
            for email in emails:
                writer.writerow([email])

        self.stdout.write(
            self.style.SUCCESS(
                f"Backed up {len(emails)} subscriber(s) to {file_path}"
            )
        )
