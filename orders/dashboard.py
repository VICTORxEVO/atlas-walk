"""
Numbers for the admin dashboard: all-time, this month, today, and per day / month.

Only real orders count as sales (paid, shipped or delivered). Orders waiting
for payment and cancelled ones are counted separately.
"""
from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

from .models import Order

REAL_STATUSES = [Order.Status.PAID, Order.Status.SHIPPED, Order.Status.DELIVERED]


def _totals(queryset):
    data = queryset.aggregate(orders=Count('id'), revenue=Sum('total'))
    return {'orders': data['orders'] or 0, 'revenue': data['revenue'] or 0}


def build_dashboard(days=30, months=12):
    today = timezone.localdate()
    real = Order.objects.filter(status__in=REAL_STATUSES)

    # One query for the last N days, then fill the gaps with zeros for the chart
    start = today - timedelta(days=days - 1)
    daily_rows = (
        real.filter(created_at__date__gte=start)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(orders=Count('id'), revenue=Sum('total'))
    )
    by_day = {row['day']: row for row in daily_rows}
    peak = max([row['orders'] for row in by_day.values()] or [0]) or 1  # bar height = share of the busiest day

    last_days = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        row = by_day.get(day, {'orders': 0, 'revenue': 0})
        last_days.append({
            'date': day,
            'orders': row['orders'],
            'revenue': row['revenue'] or 0,
            'percent': round(row['orders'] * 100 / peak),
        })

    monthly = (
        real.annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(orders=Count('id'), revenue=Sum('total'))
        .order_by('-month')[:months]
    )
    status_labels = dict(Order.Status.choices)
    statuses = Order.objects.values('status').annotate(count=Count('id')).order_by('status')

    return {
        'all_time': _totals(real),
        'this_month': _totals(real.filter(created_at__year=today.year, created_at__month=today.month)),
        'today': _totals(real.filter(created_at__date=today)),
        'awaiting_payment': Order.objects.filter(status=Order.Status.PENDING).count(),
        'cancelled': Order.objects.filter(status=Order.Status.CANCELLED).count(),
        'days': last_days,
        'monthly': list(monthly),
        'statuses': [{'label': status_labels[s['status']], 'count': s['count']} for s in statuses],
    }
