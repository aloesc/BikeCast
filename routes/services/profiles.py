from django.db import transaction

from routes.models import RiderProfile


@transaction.atomic
def register_rider(form):
    user = form.save(commit=False)
    user.save()
    RiderProfile.objects.create(user=user)
    return user


def save_profile(form, user):
    profile = form.save(commit=False)
    RiderProfile.objects.update_or_create(user=user, defaults={
        field: getattr(profile, field) for field in form.Meta.fields
    })
