"""Secret-free dependency discovery; does not import providers or read .env."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import sys

PROFILES = {
    "bootstrap": (),
    "data": ("duckdb", "pyarrow", "pandas"),
    "llm": ("httpx", "jsonschema"),
    "build": ("setuptools", "build"),
}


def inspect_environment(profile: str = "bootstrap") -> dict:
    """Report discovery only. Dependency presence does not prove a pipeline run."""
    if profile not in PROFILES:
        raise ValueError("Unknown environment profile")
    dependencies = []
    for name in PROFILES[profile]:
        available = importlib.util.find_spec(name) is not None
        try:
            version = importlib.metadata.version(name) if available else None
        except importlib.metadata.PackageNotFoundError:
            version = None
        dependencies.append({"name": name, "available": available, "version": version})
    supported_python = sys.version_info >= (3, 12)
    ready = supported_python and all(item["available"] for item in dependencies)
    return {
        "profile": profile,
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "python_supported": supported_python,
        "dependencies": dependencies,
        "status": "READY_FOR_CHECKS" if ready else "BLOCKED_DEPENDENCIES",
        "pipeline_validated": False,
        "network_called": False,
        "scope": "module discovery only; no provider, build or data pipeline execution",
    }
