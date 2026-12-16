from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path


def home(request):
    """The backend has no pages of its own, so point visitors to the app."""
    app_url = settings.CORS_ALLOWED_ORIGINS[0]
    return HttpResponse(
        "<h1>Weather-Aware Truck Routing: backend is running</h1>"
        f'<p>Open the app at <a href="{app_url}">{app_url}</a>.</p>'
    )


urlpatterns = [
    path("", home),
    path("api/", include("routing.urls")),
]
