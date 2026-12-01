from django.db import transaction


@transaction.atomic
def save_route(form, points, user):
    route = form.save(commit=False)
    if route._state.adding:
        route.created_by = user
    else:
        type(route).objects.select_for_update().get(pk=route.pk)
    route.save()
    form.save_m2m()
    points.instance = route
    changes = points.save(commit=False)
    for point in points.deleted_objects:
        point.delete()

    # Free all orders that will change before assigning their final values.
    used = set(route.points.values_list('order', flat=True))
    used.update(point.order for point in changes)
    temporary_orders = (order for order in range(32768) if order not in used)
    for point, changed_fields in points.changed_objects:
        if 'order' in changed_fields:
            route.points.filter(pk=point.pk).update(order=next(temporary_orders))
    for point in changes:
        point.save()
    return route
