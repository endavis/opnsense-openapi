"""Example usage of OpenAPI integration with OPNsense client.

This example demonstrates how to use the integrated OpenAPI features
to discover, describe and call API endpoints.

Prerequisites:
1. Set environment variables or update the credentials below
2. Ensure network access to your OPNsense instance
"""

import os

from opnsense_openapi import OPNsenseClient
from opnsense_openapi.tls import resolve_verify_ssl


def main() -> None:
    """Example demonstrating OpenAPI integration."""
    # Initialize client with automatic version detection
    print("=== Initializing Client ===")

    # Try to use specified version from environment, or auto-detect
    spec_version = os.getenv("OPNSENSE_VERSION")

    if spec_version:
        print(f"Using specified version from OPNSENSE_VERSION: {spec_version}")
    else:
        print("No version specified, attempting auto-detection...")

    client = OPNsenseClient(
        base_url=os.getenv("OPNSENSE_URL", "https://opnsense.local"),
        api_key=os.getenv("OPNSENSE_API_KEY", "your-api-key"),
        api_secret=os.getenv("OPNSENSE_API_SECRET", "your-api-secret"),
        verify_ssl=resolve_verify_ssl(),
        spec_version=spec_version,  # Use specified version if provided
        auto_detect_version=spec_version is None,  # Only auto-detect if not specified
    )

    if client._detected_version:
        print(f"Successfully detected version: {client._detected_version}")
    elif spec_version:
        print(f"Using manually specified version: {spec_version}")
    else:
        print("\n⚠ Warning: Could not determine OPNsense version!")
        print("OpenAPI features will not be available.")
        print("\nTo use OpenAPI features, either:")
        print("  1. Set OPNSENSE_VERSION environment variable (e.g., '24.7.1')")
        print("  2. Ensure API access to version detection endpoints")
        return

    try:
        # Example 1: List all available endpoints
        print("\n=== Available Endpoints (first 10) ===")
        endpoints = client.list_endpoints()
        print(f"Total endpoints: {len(endpoints)}")
        for path, method, summary in endpoints[:10]:
            summary_text = summary if summary else "No description"
            print(f"  {method:7} {path:50} - {summary_text}")

        # Example 2: Search for specific endpoints
        print("\n=== Firewall-related Endpoints ===")
        firewall_endpoints = [
            (path, method, summary)
            for path, method, summary in endpoints
            if "firewall" in path.lower()
        ]
        print(f"Found {len(firewall_endpoints)} firewall endpoints")
        for path, method, _summary in firewall_endpoints[:5]:
            print(f"  {method:7} {path}")

        # Example 3: Get detailed endpoint information
        print("\n=== Endpoint Details ===")
        # Pick a common endpoint to inspect
        if firewall_endpoints:
            example_path, example_method, _ = firewall_endpoints[0]
            info = client.describe_endpoint(example_path, example_method)

            print(f"Endpoint: {info.method} {info.path}")
            print(f"Summary: {info.summary or 'N/A'}")

            for title, parameters in (
                ("Path Parameters", info.path_parameters),
                ("Query Parameters", info.query_parameters),
            ):
                if parameters:
                    print(f"\n{title}:")
                    for param in parameters:
                        req = "required" if param.required else "optional"
                        kind = (param.schema or {}).get("type")
                        print(f"  - {param.name} ({kind}, {req})")

            if info.request_schema:
                print("\nRequest body schema:")
                print(f"  {info.request_schema}")

        # Example 4: Call an endpoint from the spec on the client's own session
        print("\n=== Calling an Endpoint ===")
        result = client.call_endpoint("/api/core/firmware/info")
        print(f"Response keys: {sorted(result)[:5]}")

    except Exception as e:
        print(f"Error: {e}")
        return

    print("\n✓ Example completed successfully")


if __name__ == "__main__":
    main()
