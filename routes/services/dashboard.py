from . import analytics


def dashboard_context():
    duration = analytics.duration_vs_elevation()
    return {
        'cities': analytics.city_summary().to_dict('records'),
        'duration_rows': duration.to_dict('records'),
        'correlation': duration.attrs['pearson_r'],
    }
