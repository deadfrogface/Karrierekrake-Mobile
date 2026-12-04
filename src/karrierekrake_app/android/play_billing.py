"""Google Play Billing on Android (Play Billing Library 7, called from Python through Chaquopy).

One product: the one-time in-app purchase ``vollversion`` (price is set in the Play Console). Play Billing reports
results through callbacks on the main thread; they are turned into awaitable futures, never blocking waits.
Purchases are checked on the device only (no own licence server, studio decision); Play itself refunds a purchase
that is not acknowledged within three days, so every purchase is acknowledged here.
Implements ``karrierekrake_app.contracts.Billing``; the purchase logic never imports this module.
"""
from __future__ import annotations

import asyncio
import logging

from karrierekrake_app.android.settings import SETTINGS
from karrierekrake_app.contracts import Outcome

logger = logging.getLogger(__name__)

TIMEOUT = SETTINGS["store_timeout_seconds"]

_OK, _USER_CANCELED, _ITEM_ALREADY_OWNED = 0, 1, 7
_PURCHASED, _PENDING = 1, 2  # Purchase.PurchaseState
_INAPP = "inapp"  # BillingClient.ProductType.INAPP


class PlayBilling:
    """Google Play Billing Library 7 (gradle: com.android.billingclient:billing:7.1.1)."""

    def __init__(self, activity) -> None:
        from java import dynamic_proxy, jclass  # Chaquopy, only on Android

        self._activity = activity
        self._jclass = jclass
        self._proxy = dynamic_proxy
        self._loop = asyncio.get_event_loop()
        self._purchase_future: asyncio.Future | None = None
        api = "com.android.billingclient.api."
        self._BillingClient = jclass(api + "BillingClient")
        listener_type = jclass(api + "PurchasesUpdatedListener")
        billing = self

        class _Updated(dynamic_proxy(listener_type)):
            def onPurchasesUpdated(self, result, purchases):  # noqa: N802 - Java interface
                billing._on_updated(result.getResponseCode(), list(purchases) if purchases is not None else [])

        pending = jclass(api + "PendingPurchasesParams").newBuilder().enableOneTimeProducts().build()
        self._listener = _Updated()
        self._client = (self._BillingClient.newBuilder(activity).setListener(self._listener)
                        .enablePendingPurchases(pending).build())
        self._product_id = ""

    def available(self) -> bool:
        return True

    def _settle(self, future: asyncio.Future, value) -> None:
        self._loop.call_soon_threadsafe(lambda: future.done() or future.set_result(value))

    async def _connect(self) -> bool:
        if self._client.isReady():
            return True
        future = self._loop.create_future()
        listener_type = self._jclass("com.android.billingclient.api.BillingClientStateListener")
        outer = self

        class _State(self._proxy(listener_type)):
            def onBillingSetupFinished(self, result):  # noqa: N802
                outer._settle(future, result.getResponseCode() == _OK)

            def onBillingServiceDisconnected(self):  # noqa: N802
                outer._settle(future, False)

        self._state_listener = _State()  # keep a reference while Java holds the proxy
        self._client.startConnection(self._state_listener)
        try:
            return bool(await asyncio.wait_for(future, TIMEOUT))
        except asyncio.TimeoutError:
            return False

    async def _acknowledge(self, purchase) -> None:
        if purchase.isAcknowledged():
            return
        api = "com.android.billingclient.api."
        params = self._jclass(api + "AcknowledgePurchaseParams").newBuilder() \
            .setPurchaseToken(purchase.getPurchaseToken()).build()
        future = self._loop.create_future()
        outer = self

        class _Ack(self._proxy(self._jclass(api + "AcknowledgePurchaseResponseListener"))):
            def onAcknowledgePurchaseResponse(self, result):  # noqa: N802
                outer._settle(future, result.getResponseCode())

        self._ack_listener = _Ack()
        self._client.acknowledgePurchase(params, self._ack_listener)
        try:
            await asyncio.wait_for(future, TIMEOUT)
        except asyncio.TimeoutError:
            logger.warning("play billing: acknowledge timed out; retried on the next start")

    def _matches(self, purchase, product_id: str) -> bool:
        return product_id in [str(p) for p in purchase.getProducts()]

    async def owned(self, product_id: str) -> bool | None:
        try:
            if not await self._connect():
                return None
            api = "com.android.billingclient.api."
            params = self._jclass(api + "QueryPurchasesParams").newBuilder() \
                .setProductType(_INAPP).build()
            future = self._loop.create_future()
            outer = self

            class _Purchases(self._proxy(self._jclass(api + "PurchasesResponseListener"))):
                def onQueryPurchasesResponse(self, result, purchases):  # noqa: N802
                    outer._settle(future, (result.getResponseCode(), list(purchases or [])))

            self._query_listener = _Purchases()
            self._client.queryPurchasesAsync(params, self._query_listener)
            code, purchases = await asyncio.wait_for(future, TIMEOUT)
            if code != _OK:
                return None
            for purchase in purchases:
                if self._matches(purchase, product_id) and purchase.getPurchaseState() == _PURCHASED:
                    await self._acknowledge(purchase)
                    return True
            return False
        except Exception:  # noqa: BLE001 - store trouble must never crash the app
            logger.exception("play billing: query failed")
            return None

    async def _details(self, product_id: str):
        api = "com.android.billingclient.api."
        product = self._jclass(api + "QueryProductDetailsParams$Product").newBuilder() \
            .setProductId(product_id).setProductType(_INAPP).build()
        params = self._jclass(api + "QueryProductDetailsParams").newBuilder() \
            .setProductList(self._jclass("java.util.Collections").singletonList(product)).build()
        future = self._loop.create_future()
        outer = self

        class _Details(self._proxy(self._jclass(api + "ProductDetailsResponseListener"))):
            def onProductDetailsResponse(self, result, details):  # noqa: N802
                outer._settle(future, (result.getResponseCode(), list(details or [])))

        self._details_listener = _Details()
        self._client.queryProductDetailsAsync(params, self._details_listener)
        code, details = await asyncio.wait_for(future, TIMEOUT)
        return details[0] if code == _OK and details else None

    async def purchase(self, product_id: str) -> Outcome:
        try:
            if not await self._connect():
                return "unavailable"
            details = await self._details(product_id)
            if details is None:
                return "unavailable"
            api = "com.android.billingclient.api."
            item = self._jclass(api + "BillingFlowParams$ProductDetailsParams").newBuilder() \
                .setProductDetails(details).build()
            flow = self._jclass(api + "BillingFlowParams").newBuilder() \
                .setProductDetailsParamsList(self._jclass("java.util.Collections").singletonList(item)).build()
            self._product_id = product_id
            self._purchase_future = self._loop.create_future()
            started = self._client.launchBillingFlow(self._activity, flow)
            if started.getResponseCode() == _ITEM_ALREADY_OWNED:
                return "already_owned"
            if started.getResponseCode() != _OK:
                return "error"
            code, purchases = await self._purchase_future  # the user may take as long as they like
            if code == _USER_CANCELED:
                return "cancelled"
            if code == _ITEM_ALREADY_OWNED:
                return "already_owned"
            if code != _OK:
                return "error"
            for purchase in purchases:
                if not self._matches(purchase, product_id):
                    continue
                if purchase.getPurchaseState() == _PENDING:
                    return "pending"
                if purchase.getPurchaseState() == _PURCHASED:
                    await self._acknowledge(purchase)
                    return "purchased"
            return "error"
        except Exception:  # noqa: BLE001
            logger.exception("play billing: purchase failed")
            return "error"

    def _on_updated(self, code: int, purchases: list) -> None:
        future = self._purchase_future
        if future is not None:
            self._settle(future, (code, purchases))
