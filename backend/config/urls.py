from django.http import HttpResponse
from django.urls import include, path


def home(request):
    """The backend has no pages of its own, so point visitors to the app."""
    return HttpResponse(
        "<h1>Weather-Aware Truck Routing: backend is running</h1>"
        '<p>Open the app at <a href="http://localhost:5173">http://localhost:5173</a>.</p>'
    )


urlpatterns = [
    path("", home),
    path("api/", include("routing.urls")),
]
