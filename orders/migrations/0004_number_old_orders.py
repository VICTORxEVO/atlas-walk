"""Give a number to orders placed before order numbers existed."""
from django.db import migrations
from django.utils import timezone


def number_old_orders(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    DailyOrderCounter = apps.get_model('orders', 'DailyOrderCounter')
    for order in Order.objects.filter(order_number='').order_by('created_at', 'pk'):
        # Same format as next_order_number(): year-day-month, then the count of that day
        day = timezone.localtime(order.created_at).date()
        counter, _created = DailyOrderCounter.objects.get_or_create(day=day)
        order.order_number = f'{day:%Y}-{day:%d}-{day:%m}_{counter.last:02d}'
        order.save(update_fields=['order_number'])
        counter.last += 1
        counter.save(update_fields=['last'])


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0003_order_oversold'),
    ]

    operations = [
        migrations.RunPython(number_old_orders, migrations.RunPython.noop),
    ]
