"""Клиент к API панели H1 (h1cloud) — https://my.h1cloud.net/api-docs#h1-panel-api

Авторизация — токен панели из раздела «API-доступ» (не ключ кабинета h1_…).
В mock-режиме (H1_PANEL_MOCK=true в .env) отдаёт фейковую ссылку, чтобы
можно было прогнать весь флоу бота без обращения к панели.
"""

import asyncio
import time
import uuid
from urllib.parse import quote

import httpx

from bot.config import Config
from bot.plans import DEVICE_LIMIT


class H1PanelError(RuntimeError):
    pass


class H1PanelClient:
    def __init__(self, config: Config):
        self._config = config
        self._http = httpx.AsyncClient(
            base_url=config.h1_panel_url.rstrip("/"),
            headers={"Authorization": f"Bearer {config.h1_panel_token}"},
            timeout=httpx.Timeout(30, connect=6),
        )
        self._fed_nodes: list[str] = []
        self._fed_nodes_loaded_at = 0.0

    async def close(self) -> None:
        await self._http.aclose()

    async def upsert_user(
        self, *, username: str, days: int, traffic_gb: int | None, device_limit: int = DEVICE_LIMIT
    ) -> str:
        """Создаёт клиента или продлевает существующего на `days` дней.

        Возвращает subscription-ссылку, которую вставляют в Happ/v2rayNG.
        """
        if self._config.h1_panel_mock:
            return self._mock_subscription_url(username)

        # 0 в панели = безлимит, у нас безлимит — None
        traffic_limit_gb = traffic_gb or 0

        existing = await self._get_client(username)
        if existing is None:
            payload: dict = {
                "name": username,
                "uuid": str(uuid.uuid4()),
                "days": days,
                "traffic_limit_gb": traffic_limit_gb,
                "device_limit": device_limit,
            }
            if self._config.h1_panel_inbound_ids:
                payload["inbound_ids"] = self._config.h1_panel_inbound_ids
                payload["manual"] = True
            if self._config.h1_panel_channels:
                payload["channels"] = self._config.h1_panel_channels
            client = await self._request("POST", "/api/create", json=payload)
        else:
            # PATCH с days продлевает от max(текущий срок, сейчас) — так же
            # считает и record_subscription в БД бота
            client = await self._request(
                "PATCH",
                f"/api/clients/{quote(username, safe='')}",
                json={"days": days, "traffic_limit_gb": traffic_limit_gb, "device_limit": device_limit},
            )

        # Связанные панели должны получить того же клиента с тем же UUID.
        # Иначе одна подписка будет содержать только главный сервер.
        client_uuid = client.get("uuid") or (existing or {}).get("uuid")
        if not client_uuid:
            fetched = await self._get_client(username)
            client_uuid = (fetched or {}).get("uuid")
        if not client_uuid:
            raise H1PanelError(f"Панель не вернула UUID для {username}")
        await self._sync_federation(
            username=username,
            client_uuid=client_uuid,
            days=days,
            traffic_limit_gb=traffic_limit_gb,
            device_limit=device_limit,
        )

        url = self._extract_sub_url(client)
        if url is None:
            # на случай, если PATCH/POST не вернул ссылку — дочитываем клиента
            fetched = await self._get_client(username)
            url = self._extract_sub_url(fetched) if fetched else None
        if url is None:
            raise H1PanelError(f"Панель не вернула ссылку подписки для {username}: {client}")
        return url

    async def set_device_limit(self, username: str, device_limit: int) -> None:
        """Меняет только лимит устройств, срок и трафик не трогает."""
        if self._config.h1_panel_mock:
            return
        await self._request(
            "PATCH", f"/api/clients/{quote(username, safe='')}", json={"device_limit": device_limit}
        )
        for node_id in await self._get_federation_nodes():
            remote = await self._get_fed_client(node_id, username)
            if remote is not None:
                await self._request(
                    "PATCH",
                    f"/api/fed/lproxy/{quote(node_id, safe='')}/clients/{quote(username, safe='')}",
                    json={"device_limit": device_limit},
                )

    async def get_subscription_url(self, username: str) -> str | None:
        """Возвращает текущую subscription-ссылку без изменения срока/лимита."""
        if self._config.h1_panel_mock:
            return self._mock_subscription_url(username)

        client = await self._get_client(username)
        if client is None:
            return None
        return self._extract_sub_url(client)

    async def _get_client(self, username: str) -> dict | None:
        resp = await self._raw_request("GET", f"/api/clients/{quote(username, safe='')}")
        if resp.status_code == 404:
            return None
        return self._unwrap(resp)

    async def _get_federation_nodes(self) -> list[str]:
        # Ответ /fed/lagg тяжёлый (в нём есть клиенты), поэтому кэшируем список.
        if self._fed_nodes and time.monotonic() - self._fed_nodes_loaded_at < 300:
            return self._fed_nodes
        data = await self._request("GET", "/api/fed/lagg")
        nodes = data.get("nodes", []) if isinstance(data, dict) else []
        self._fed_nodes = [str(node["id"]) for node in nodes if node.get("id") and node.get("online", True)]
        self._fed_nodes_loaded_at = time.monotonic()
        return self._fed_nodes

    async def _get_fed_client(self, node_id: str, username: str) -> dict | None:
        path = f"/api/fed/lproxy/{quote(node_id, safe='')}/clients/{quote(username, safe='')}"
        resp = await self._raw_request("GET", path)
        if resp.status_code == 404:
            return None
        return self._unwrap(resp)

    async def _sync_federation(
        self,
        *,
        username: str,
        client_uuid: str,
        days: int,
        traffic_limit_gb: int,
        device_limit: int,
    ) -> None:
        for node_id in await self._get_federation_nodes():
            remote = await self._get_fed_client(node_id, username)
            if remote is None:
                await self._request(
                    "POST",
                    f"/api/fed/lproxy/{quote(node_id, safe='')}/create",
                    json={
                        "name": username,
                        "uuid": client_uuid,
                        "days": days,
                        "traffic_limit_gb": traffic_limit_gb,
                        "device_limit": device_limit,
                    },
                )
            else:
                await self._request(
                    "PATCH",
                    f"/api/fed/lproxy/{quote(node_id, safe='')}/clients/{quote(username, safe='')}",
                    json={
                        "days": days,
                        "traffic_limit_gb": traffic_limit_gb,
                        "device_limit": device_limit,
                    },
                )

    async def _request(self, method: str, url: str, **kwargs) -> dict:
        resp = await self._raw_request(method, url, **kwargs)
        return self._unwrap(resp)

    async def _raw_request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """H1Cloud иногда не принимает первые TCP/TLS-соединения после миграции.

        Четыре попытки покрывают наблюдавшийся сценарий: два connect timeout,
        затем нормальный ответ. Для изменяющих запросов повторяем только ошибки
        соединения, когда запрос ещё не дошёл до панели. Read timeout повторяем
        лишь для GET, чтобы случайно не продлить подписку дважды.
        """
        last_error: httpx.HTTPError | None = None
        for attempt in range(4):
            try:
                return await self._http.request(method, url, **kwargs)
            except httpx.HTTPError as exc:
                safe_to_retry = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)) or (
                    method.upper() == "GET" and isinstance(exc, (httpx.ReadTimeout, httpx.RemoteProtocolError))
                )
                if not safe_to_retry:
                    raise H1PanelError(f"Панель недоступна: {exc}") from exc
                last_error = exc
                if attempt < 3:
                    await asyncio.sleep(0.5 * (2**attempt))
        raise H1PanelError(f"Панель недоступна после 4 попыток: {last_error}") from last_error

    @staticmethod
    def _unwrap(resp: httpx.Response) -> dict:
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.is_error or data.get("ok") is False:
            raise H1PanelError(
                f"{resp.request.method} {resp.request.url.path} -> {resp.status_code}: "
                f"{data.get('error') or resp.text[:300]}"
            )
        return data.get("client", data)

    @staticmethod
    def _extract_sub_url(client: dict) -> str | None:
        return client.get("subscription_url") or client.get("sub_url") or None

    @staticmethod
    def _mock_subscription_url(username: str) -> str:
        return f"https://example.invalid/sub/{username}/mock-h1-config"
