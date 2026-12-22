from rest_framework import serializers

from .corridor import MAX_POINTS
from .planner import INTERVALS

MAX_LOAD_LB = 60_000


class PlaceSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)

    def to_internal_value(self, data):
        place = super().to_internal_value(data)
        return round(place["lat"], 5), round(place["lon"], 5)


class NaiveDateTimeField(serializers.DateTimeField):
    """Wall-clock time at the origin. The planner attaches the origin's timezone."""

    def enforce_timezone(self, value):
        if value.tzinfo is not None:
            raise serializers.ValidationError("Send local time at the origin, without an offset.")
        return value


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_local = NaiveDateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=INTERVALS)

    def validate(self, data):
        if data["origin"] == data["destination"]:
            raise serializers.ValidationError("Origin and destination are the same place.")
        return data


class HeatmapSerializer(serializers.Serializer):
    points = serializers.ListField(child=PlaceSerializer(), min_length=1, max_length=MAX_POINTS)
    departure = serializers.IntegerField(min_value=0, max_value=4_102_444_800)
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
