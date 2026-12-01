from .analytics import plan_stats
from .calculations import ride_estimates


def user_plans(user, status):
    plans = user.ride_plans.select_related('route')
    return plans.filter(status=status) if status else plans


def plan_summary(user):
    return plan_stats(user).iloc[0].to_dict()


def save_plan_changes(form):
    plan = form.save(commit=False)
    if {'planned_at', 'target_pace_kmh'} & set(form.changed_data):
        (plan.estimated_duration_min, plan.estimated_calories,
         plan.comfort_score) = ride_estimates(plan)
    plan.save()
    return plan
