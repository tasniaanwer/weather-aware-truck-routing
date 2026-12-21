from datetime import UTC, datetime

from django.http import JsonResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from . import places, planner
from .serializers import HeatmapSerializer, PlanSerializer


def health(request):
    return JsonResponse({"ok": True})


class GeocodeView(APIView):
    def get(self, request):
        query = request.query_params.get("q", "").strip()[:120]
        return Response({"places": places.search(query) if len(query) >= 3 else []})


class PlanView(APIView):
    def post(self, request):
        form = PlanSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        return Response(planner.plan(**form.validated_data))


class HeatmapView(APIView):
    def post(self, request):
        form = HeatmapSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        departure = datetime.fromtimestamp(data["departure"], UTC)
        return Response(planner.heatmap(data["points"], departure, data["load_lb"]))
