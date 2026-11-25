def favorites(request):
    """
    The ids of the products the user saved, on every page, so each ♥ button
    knows if it should be filled. One small query, only for logged-in users.
    """
    if not request.user.is_authenticated:
        return {'favorite_ids': set()}
    return {'favorite_ids': set(request.user.favorites.values_list('product_id', flat=True))}
