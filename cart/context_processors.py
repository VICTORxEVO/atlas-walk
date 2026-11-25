from .cart import Cart


def cart_count(request):
    """Number of pieces in the cart, for the badge on the header cart icon."""
    return {'cart_count': len(Cart(request))}
