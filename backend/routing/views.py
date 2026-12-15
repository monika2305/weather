from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .clients.errors import ExternalAPIError, InputError
from .serializers import HeatmapRequestSerializer, TripRequestSerializer


def _run(serializer_cls, data, fn):
    s = serializer_cls(data=data)
    if not s.is_valid():
        return Response({"error": "Invalid input.", "fields": s.errors}, status=status.HTTP_400_BAD_REQUEST)
    try:
        return Response(fn(s.validated_data))
    except InputError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except ExternalAPIError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


class RoutesView(APIView):
    """POST: geocode, route, sample, forecast, classify and rank."""

    def post(self, request):
        return _run(
            TripRequestSerializer,
            request.data,
            lambda d: services.plan_trip(
                d["origin"], d["destination"], d["departure"], d["load_lb"], int(d["interval_miles"])
            ),
        )


class HeatmapView(APIView):
    """GET: 0–48 h risk levels on a grid over the routes' bounding box."""

    def get(self, request):
        return _run(
            HeatmapRequestSerializer,
            request.query_params,
            lambda d: services.build_heatmap(
                d["south"], d["west"], d["north"], d["east"], d["departure"], d["load_lb"]
            ),
        )
