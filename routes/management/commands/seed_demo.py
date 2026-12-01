from django.core.management.base import BaseCommand

from routes.services.demo import seed_demo


class Command(BaseCommand):
    help = 'Загрузить демонстрационные маршруты, погоду и планы.'

    def handle(self, *args, **options):
        seed_demo()
        self.stdout.write(self.style.SUCCESS('Демонстрационные данные загружены.'))
