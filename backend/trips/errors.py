"""Errors that are safe to show to the driver, and how they become responses."""
from rest_framework import views
from rest_framework.response import Response


class TripError(Exception):
    """The request is valid but the trip cannot be planned."""

    status = 422


class ProviderError(TripError):
    """A routing, weather or geocoding service failed."""

    status = 502


def _first_message(detail):
    if isinstance(detail, dict):
        field, value = next(iter(detail.items()))
        message = _first_message(value)
        return message if field in ("non_field_errors", "detail") else f"{field}: {message}"
    if isinstance(detail, list):
        return _first_message(detail[0])
    return str(detail)


def exception_handler(exc, context):
    if isinstance(exc, TripError):
        return Response({"error": str(exc)}, status=exc.status)
    response = views.exception_handler(exc, context)
    if response is not None:
        response.data = {"error": _first_message(response.data)}
    return response
