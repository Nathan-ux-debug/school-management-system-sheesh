from django.db.backends.signals import connection_created
from django.dispatch import receiver


@receiver(connection_created)
def configure_sqlite_concurrency(sender, connection, **kwargs):
    """Enable WAL mode and busy timeout when running on SQLite."""
    if connection.vendor == 'sqlite':
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA journal_mode=WAL;')
            cursor.execute('PRAGMA synchronous=NORMAL;')
            cursor.execute('PRAGMA foreign_keys=ON;')
            cursor.execute('PRAGMA busy_timeout=10000;')
