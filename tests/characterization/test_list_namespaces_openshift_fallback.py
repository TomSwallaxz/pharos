"""list_namespaces falls back to OpenShift Projects when core Namespace list is 403."""

from __future__ import annotations

import pytest
from kubernetes.client.rest import ApiException

from .k8s_fakes import FakeApi, NS, items_list


class _Clients:
    def __init__(self, core_api, custom_api):
        self.core_api = core_api
        self.custom_api = custom_api


@pytest.mark.asyncio
async def test_list_namespaces_falls_back_to_openshift_projects(server, monkeypatch):
    core = FakeApi(list_namespace=ApiException(status=403, reason="Forbidden"))
    custom = FakeApi(
        list_cluster_custom_object={
            "items": [
                {"metadata": {"name": "team-b"}},
                {"metadata": {"name": "team-a"}},
                {"metadata": {}},
            ]
        }
    )
    monkeypatch.setattr(
        server,
        "_resolve_k8s",
        lambda source: (_Clients(core, custom), None),
    )
    server._namespace_cache.clear()

    result = await server.list_namespaces(source="", skip_cache=True)

    assert result == ["team-a", "team-b"]


@pytest.mark.asyncio
async def test_list_namespaces_keeps_forbidden_when_projects_also_denied(server, monkeypatch):
    core = FakeApi(list_namespace=ApiException(status=403, reason="Forbidden"))
    custom = FakeApi(
        list_cluster_custom_object=ApiException(status=403, reason="Forbidden"),
    )
    monkeypatch.setattr(
        server,
        "_resolve_k8s",
        lambda source: (_Clients(core, custom), None),
    )
    server._namespace_cache.clear()

    result = await server.list_namespaces(source="", skip_cache=True)

    assert isinstance(result, dict)
    assert result.get("code") == "forbidden"


@pytest.mark.asyncio
async def test_list_namespaces_keeps_forbidden_on_non_openshift(server, monkeypatch):
    core = FakeApi(list_namespace=ApiException(status=403, reason="Forbidden"))
    custom = FakeApi(
        list_cluster_custom_object=ApiException(status=404, reason="Not Found"),
    )
    monkeypatch.setattr(
        server,
        "_resolve_k8s",
        lambda source: (_Clients(core, custom), None),
    )
    server._namespace_cache.clear()

    result = await server.list_namespaces(source="", skip_cache=True)

    assert isinstance(result, dict)
    assert result.get("code") == "forbidden"


@pytest.mark.asyncio
async def test_list_namespaces_still_uses_core_when_allowed(server, monkeypatch):
    core = FakeApi(list_namespace=items_list([NS("alpha"), NS("beta")]))
    custom = FakeApi()  # must not be called
    monkeypatch.setattr(
        server,
        "_resolve_k8s",
        lambda source: (_Clients(core, custom), None),
    )
    server._namespace_cache.clear()

    result = await server.list_namespaces(source="", skip_cache=True)

    assert result == ["alpha", "beta"]
