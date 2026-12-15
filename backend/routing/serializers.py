from rest_framework import serializers

from .sampling import ALLOWED_INTERVALS_MILES

MAX_LOAD_LB = 200_000


class TripRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200, trim_whitespace=True)
    destination = serializers.CharField(max_length=200, trim_whitespace=True)
    departure = serializers.DateTimeField(help_text="ISO 8601; without an offset it is read as UTC")
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    interval_miles = serializers.ChoiceField(choices=ALLOWED_INTERVALS_MILES, default=10)


class HeatmapRequestSerializer(serializers.Serializer):
    south = serializers.FloatField(min_value=-90, max_value=90)
    west = serializers.FloatField(min_value=-180, max_value=180)
    north = serializers.FloatField(min_value=-90, max_value=90)
    east = serializers.FloatField(min_value=-180, max_value=180)
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)

    def validate(self, data):
        if data["south"] >= data["north"] or data["west"] >= data["east"]:
            raise serializers.ValidationError("bbox must have south < north and west < east")
        if data["north"] - data["south"] > 40 or data["east"] - data["west"] > 60:
            raise serializers.ValidationError("bbox is too large for a route corridor")
        return data
