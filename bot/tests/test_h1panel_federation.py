import unittest
from types import SimpleNamespace

import httpx

from bot.h1panel.client import H1PanelClient


class FederationTest(unittest.IsolatedAsyncioTestCase):
    async def test_get_client_retries_transient_connection_timeouts(self):
        attempts = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise httpx.ConnectTimeout("temporary timeout", request=request)
            return httpx.Response(
                200,
                json={"ok": True, "client": {"sub_url": "https://panel/sub/u"}},
                request=request,
            )

        config = SimpleNamespace(
            h1_panel_url="https://panel.test",
            h1_panel_token="token",
            h1_panel_mock=False,
            h1_panel_inbound_ids=[],
            h1_panel_channels=[],
        )
        client = H1PanelClient(config)
        await client._http.aclose()
        client._http = httpx.AsyncClient(base_url="https://panel.test", transport=httpx.MockTransport(handler))
        try:
            url = await client.get_subscription_url("tg1")
        finally:
            await client.close()

        self.assertEqual(url, "https://panel/sub/u")
        self.assertEqual(attempts, 3)

    async def test_new_client_is_created_on_online_federation_nodes_with_same_uuid(self):
        calls: list[tuple[str, str, dict | None]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = None
            if request.content:
                import json

                body = json.loads(request.content)
            calls.append((request.method, request.url.path, body))

            if request.url.path == "/api/clients/tg1":
                return httpx.Response(404, request=request)
            if request.url.path == "/api/create":
                return httpx.Response(
                    200,
                    json={"ok": True, "client": {"uuid": body["uuid"], "sub_url": "https://panel/sub/u"}},
                    request=request,
                )
            if request.url.path == "/api/fed/lagg":
                return httpx.Response(
                    200,
                    json={"ok": True, "nodes": [{"id": "10", "online": True}, {"id": "11", "online": False}]},
                    request=request,
                )
            if request.url.path == "/api/fed/lproxy/10/clients/tg1":
                return httpx.Response(404, request=request)
            if request.url.path == "/api/fed/lproxy/10/create":
                return httpx.Response(200, json={"ok": True, "client": body}, request=request)
            return httpx.Response(500, request=request)

        config = SimpleNamespace(
            h1_panel_url="https://panel.test",
            h1_panel_token="token",
            h1_panel_mock=False,
            h1_panel_inbound_ids=[],
            h1_panel_channels=[],
        )
        client = H1PanelClient(config)
        await client._http.aclose()
        client._http = httpx.AsyncClient(
            base_url="https://panel.test",
            headers={"Authorization": "Bearer token"},
            transport=httpx.MockTransport(handler),
        )
        try:
            url = await client.upsert_user(username="tg1", days=30, traffic_gb=None, device_limit=5)
        finally:
            await client.close()

        self.assertEqual(url, "https://panel/sub/u")
        local = next(body for method, path, body in calls if method == "POST" and path == "/api/create")
        remote = next(body for method, path, body in calls if method == "POST" and path == "/api/fed/lproxy/10/create")
        self.assertEqual(remote["uuid"], local["uuid"])
        self.assertFalse(any("/11/" in path for _, path, _ in calls))


if __name__ == "__main__":
    unittest.main()
