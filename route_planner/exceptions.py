from __future__ import annotations


class RouteError(Exception):
    """Base class for all domain errors in this application."""


class GeocodingError(RouteError):
    """Location could not be resolved to coordinates.

    Indicates a user input problem — the caller should return HTTP 400.
    """


class RoutingError(RouteError):
    """OpenRouteService call failed.

    Indicates an upstream dependency failure — caller should return HTTP 503.
    """


class NoStationsError(RouteError):
    """No fuel stations exist within the route corridor.

    This is a valid business-logic outcome for very remote routes.
    Caller should return HTTP 422.
    """


class ConfigurationError(RouteError):
    """Application is misconfigured (e.g. missing ORS API key).

    Indicates an operator error — caller should return HTTP 500.
    """
