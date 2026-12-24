"""OpenAPI specification generator for OPNsense API controllers.

``OpenApiGenerator`` turns the controllers the parser read into one OpenAPI 3.0.3 JSON file:
paths and operations from the actions, schemas from the model XML files. It writes no Python.
"""

from .openapi_generator import OpenApiGenerator

__all__ = ["OpenApiGenerator"]
