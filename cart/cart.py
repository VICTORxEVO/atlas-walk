"""
The shopping cart, stored in the visitor's SESSION.

What is a session?
    When someone visits the site, Django gives their browser a cookie with a
    random id. On the server, Django keeps a small dictionary for that id:
    request.session. Whatever we put in it is still there on the next page.

Why the session and not the database?
    Visitors can shop WITHOUT an account. The session also survives logging in
    (Django keeps the data when you log in), so the cart follows the user.

What we store:  {"<variant id>": <quantity>, ...}
    Only ids and quantities. Prices, names and stock are always read fresh
    from the database, so a price change in the admin shows up immediately
    and nobody can change a price by editing their cookie.
"""
from decimal import Decimal

from django.conf import settings

from catalog.models import ProductVariant

CART_SESSION_KEY = 'cart'


class Cart:
    def __init__(self, request):
        self.session = request.session
        # The session stores JSON, so the keys are strings: {"12": 2}
        # .get (not setdefault): just LOOKING at the cart must not create a
        # session; it's only saved once something is added.
        self.items = dict(self.session.get(CART_SESSION_KEY, {}))
        self._lines = None  # cache for lines()

    # ---------- Changing the cart ----------

    def add(self, variant, quantity=1):
        """Add to what's already in the cart, never more than the stock."""
        key = str(variant.id)
        wanted = self.items.get(key, 0) + quantity
        added = self.set(variant, wanted)
        return added

    def set(self, variant, quantity):
        """
        Set the exact quantity (0 removes the item).
        Returns the quantity really kept, which may be lower than asked
        if there isn't enough stock.
        """
        key = str(variant.id)
        quantity = max(0, min(quantity, variant.stock, settings.CART_MAX_QUANTITY))
        if quantity == 0:
            self.items.pop(key, None)
        else:
            self.items[key] = quantity
        self._save()
        return quantity

    def remove(self, variant_id):
        self.items.pop(str(variant_id), None)
        self._save()

    def remove_bought(self, order_items):
        """
        Take the bought pieces out of the cart after paying.
        Anything added in another tab while paying stays in the cart.
        """
        for item in order_items:
            key = str(item.variant_id)
            left = self.items.get(key, 0) - item.quantity
            if left > 0:
                self.items[key] = left
            else:
                self.items.pop(key, None)
        self._save()

    def _save(self):
        if self.items:
            self.session[CART_SESSION_KEY] = self.items
        else:
            self.session.pop(CART_SESSION_KEY, None)
        self._lines = None

    # ---------- Reading the cart ----------

    def lines(self):
        """
        One "line" per item, with everything the page needs:
        variant, product, quantity, unit price, line total.
        Loads all variants in ONE database query.
        """
        if self._lines is not None:
            return self._lines

        ids = [int(key) for key in self.items]
        variants = (
            ProductVariant.objects
            .filter(id__in=ids, product__is_active=True)
            .select_related('product', 'size', 'color')
            .prefetch_related('product__images')
        )
        lines = []
        for variant in variants:
            quantity = self.items[str(variant.id)]
            lines.append({
                'variant': variant,
                'product': variant.product,
                'quantity': quantity,
                'unit_price': variant.product.price,
                'total': variant.product.price * quantity,
                'max_quantity': min(variant.stock, settings.CART_MAX_QUANTITY),
            })
        # Same order as they were added (dicts remember insertion order)
        order = {key: i for i, key in enumerate(self.items)}
        lines.sort(key=lambda line: order[str(line['variant'].id)])

        # Forget items that no longer exist (deleted or hidden in the admin)
        found = {str(line['variant'].id) for line in lines}
        if found != set(self.items):
            self.items = {key: qty for key, qty in self.items.items() if key in found}
            self._save()

        self._lines = lines
        return lines

    def __iter__(self):
        return iter(self.lines())

    def __len__(self):
        """Number of pieces in the cart (2 tees + 1 jacket = 3)."""
        if not self.items:
            return 0
        return sum(line['quantity'] for line in self.lines())

    @property
    def subtotal(self):
        return sum((line['total'] for line in self.lines()), Decimal('0'))

    @property
    def shipping(self):
        """Free delivery above the threshold, otherwise a flat price."""
        if not self.lines() or self.subtotal >= settings.FREE_SHIPPING_THRESHOLD:
            return Decimal('0')
        return settings.SHIPPING_COST

    @property
    def total(self):
        return self.subtotal + self.shipping

    @property
    def free_shipping_remaining(self):
        """How much more to spend to get free delivery (0 if already free)."""
        return max(Decimal('0'), settings.FREE_SHIPPING_THRESHOLD - self.subtotal)

    @property
    def free_shipping_progress(self):
        """0 to 100, for the progress bar."""
        if settings.FREE_SHIPPING_THRESHOLD <= 0:
            return 100
        return min(100, int(self.subtotal / settings.FREE_SHIPPING_THRESHOLD * 100))
