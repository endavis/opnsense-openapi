"""Base HTTP client for OPNsense API."""

from .base import APIResponseError, OPNsenseClient, UnknownEndpointError

__all__ = ["APIResponseError", "OPNsenseClient", "UnknownEndpointError"]
