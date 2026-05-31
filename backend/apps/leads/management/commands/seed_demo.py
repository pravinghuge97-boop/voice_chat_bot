from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from apps.leads.models import Lead


class Command(BaseCommand):
    help = 'Seed demo data for MVP'

    def handle(self, *args, **kwargs):
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@example.com', 'admin1234')

        if Lead.objects.count() == 0:
            Lead.objects.create(
                business_name='Orion Trade LLP',
                phone_number='+919876543210',
                required_documents=['GST Certificate', 'Company Profile', 'PAN Card'],
            )
            Lead.objects.create(
                business_name='BluePeak Retail Pvt Ltd',
                phone_number='+919812345678',
                required_documents=['GST Certificate', 'Incorporation Certificate'],
            )

        self.stdout.write(self.style.SUCCESS('Seed data created.'))
