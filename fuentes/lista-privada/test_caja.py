"""Pruebas locales sin clientes AWS, red ni claves."""
import base64
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import caja


IMAGE = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
         "+A8AAQUBAScY42YAAAAASUVORK5CYII=")
QR = {"id": "AB12CD34EF", "qrImage": IMAGE, "qrString": "descartar"}
NOW = 1800000000
CONFIRM = '{"confirmar":"UN CENTAVO"}'


class Table:
    def __init__(self):
        self.item = None

    def get_item(self, Key, ConsistentRead):
        assert Key == {"pk": "caja#ejemplo"} and ConsistentRead is True
        return {"Item": deepcopy(self.item)} if self.item else {}

    def put_item(self, Item, ConditionExpression, **kwargs):
        if ConditionExpression == "attribute_not_exists(pk)":
            if self.item is not None:
                raise RuntimeError
        else:
            assert ConditionExpression == "#v = :v AND pedido = :p"
            assert kwargs["ExpressionAttributeNames"] == {"#v": "version"}
            values = kwargs["ExpressionAttributeValues"]
            if (values[":v"], values[":p"]) != (self.item["version"], self.item["pedido"]):
                raise RuntimeError
        self.item = deepcopy(Item)


class CajaTests(unittest.TestCase):
    def setUp(self):
        self.table = Table()
        self.enterContext(patch.dict(os.environ, {
            "TABLE": "test", "PEY_PARAM": "test", "ENABLED": "yes", "UNTIL": str(NOW + 7200)
        }, clear=True))
        self.clock = self.enterContext(patch.object(caja.time, "time", return_value=NOW))
        self.db = self.enterContext(patch.object(caja, "_table", return_value=self.table))
        self.enterContext(patch.object(caja, "_token", return_value="simulado"))
        self.http = self.enterContext(patch.object(caja, "HTTPSConnection"))
        self.pey = self.enterContext(patch.object(caja, "_pey", return_value=QR))

    def call(self, route=caja.CHECK, body=None, **fields):
        event = {
            "version": "2.0", "routeKey": route, "requestContext": {
                "http": {"method": "POST"}, "authorizer": {"iam": {"userArn": "simulado"}}
            },
            "body": body if body is not None else (CONFIRM if route == caja.ISSUE else "{}"),
            **fields,
        }
        response = caja.handler(event, None)
        self.assertEqual(response["headers"]["Cache-Control"], "no-store")
        result = json.loads(response["body"])
        self.assertLessEqual(set(result), {"estado", "salidas", "imagen"})
        self.assertIn(result["salidas"], [0, 1])
        if "imagen" in result:
            self.assertEqual((route, response["statusCode"]), (caja.ISSUE, 201))
        return result

    def issue(self):
        self.assertEqual(self.call(caja.ISSUE),
                         {"estado": "pendiente", "salidas": 0, "imagen": IMAGE})
        item = self.table.item
        self.pey.assert_called_with("simulado", "/codi/qr", {
            "amount": 0.01, "concept": "Lista Surtida LS01", "expiration": 360,
            "generateImage": True, "metadata": {"orderId": item["pedido"]},
        })
        self.assertEqual(item["vence"], NOW + 360)
        self.assertEqual(set(item), {"pk", "version", "estado", "pedido", "qr", "vence", "salidas"})
        self.row = {
            "id": "01HXYZTXN1234567890ABCDE00", "amount": Decimal("0.01"),
            "currency": "MXN", "paymentMethod": "CODI", "status": "PAID",
            "metadata": {"externalMetadata": {"orderId": item["pedido"]}, "extra": "descartar"},
        }
        self.pey.return_value = {"items": [self.row], "nextToken": None}

    def test_closed(self):
        for flag, until in [("", NOW + 700), ("true", NOW + 700), ("yes", NOW),
                            ("yes", NOW + 7201), ("yes", "x"), ("yes", NOW + 360)]:
            os.environ.update(ENABLED=flag, UNTIL=str(until))
            self.assertEqual(self.call(caja.ISSUE)["estado"], "cerrado")
        self.pey.assert_not_called()
        self.assertIsNone(self.table.item)

    def test_input(self):
        self.assertEqual(self.call(requestContext={})["estado"], "cerrado")
        self.assertEqual(self.call("POST /otra")["estado"], "cerrado")
        for body in ("{}", '{"confirmar":"UN CENTAVO","orderId":"1"}',
                     '{"confirmar":"otro","confirmar":"UN CENTAVO"}', "null", "["):
            self.assertEqual(self.call(caja.ISSUE, body)["estado"], "error")
        self.assertEqual(self.call(caja.CHECK, CONFIRM)["estado"], "error")
        self.assertEqual(self.call(caja.RELEASE, rawQueryString="x=1")["estado"], "error")
        self.db.assert_not_called()

    def test_single_release(self):
        self.assertEqual(self.call()["estado"], "nuevo")
        self.issue()
        self.assertEqual(self.call(caja.ISSUE), {"estado": "revision", "salidas": 0})
        self.pey.assert_called_once()
        self.assertEqual(self.call(), {"estado": "pagado", "salidas": 0})
        self.assertEqual(self.call(caja.RELEASE), {"estado": "entregado", "salidas": 1})
        self.pey.assert_called_with("simulado", "/transaction/codi/qr/AB12CD34EF")
        self.assertEqual(self.pey.call_count, 3)
        self.assertEqual(self.call(caja.RELEASE), {"estado": "revision", "salidas": 1})
        self.assertEqual(self.call(), {"estado": "entregado", "salidas": 1})
        self.assertNotIn("descartar", str(self.table.item))
        self.pey.return_value["items"].append(dict(self.row, id="01HXYZTXN1234567890ABCDE01"))
        self.assertEqual(self.call(), {"estado": "revision", "salidas": 1})
        self.assertEqual(self.table.item["salidas"], 1)

    def test_pending_never_releases(self):
        self.issue()
        self.pey.return_value["items"] = []
        self.assertEqual(self.call(caja.RELEASE)["estado"], "pendiente")
        self.pey.return_value["items"] = [dict(self.row, status="PENDING")]
        self.assertEqual(self.call(caja.RELEASE)["estado"], "pendiente")
        self.pey.return_value["items"] = [self.row]
        self.assertEqual(self.call(caja.RELEASE), {"estado": "pagado", "salidas": 0})

    def test_expired(self):
        self.issue()
        self.clock.return_value = NOW + 360
        self.pey.return_value["items"] = []
        self.assertEqual(self.call()["estado"], "vencido")
        self.pey.return_value["items"] = [self.row]
        self.assertEqual(self.call(caja.RELEASE), {"estado": "revision", "salidas": 0})

    def test_unconfirmed_issue(self):
        for response in (TimeoutError(), dict(QR, qrImage=None), dict(QR, qrImage="x"),
                         dict(QR, qrImage=base64.b64encode(b"\x89PNG\r\n\x1a\ntest").decode()),
                         dict(QR, id="../otro")):
            self.table.item = None
            self.pey.side_effect = [response]
            self.assertEqual(self.call(caja.ISSUE)["estado"], "revision")
            self.assertEqual(self.table.item["estado"], "revision")
            self.pey.reset_mock()
            self.assertEqual(self.call(caja.ISSUE)["estado"], "revision")
            self.assertEqual(self.call()["estado"], "revision")
            self.pey.assert_not_called()

    def test_second_read_must_match(self):
        self.issue()
        self.assertEqual(self.call()["estado"], "pagado")
        saved = deepcopy(self.table.item)
        bad_rows = [
            {"amount": "0.01"}, {"amount": Decimal("0.0100000000000000001")},
            {"currency": "USD"}, {"paymentMethod": "other"}, {"status": "PENDING"},
            {"status": "OTHER"}, {"metadata": {}}, {"metadata": {"externalMetadata": {"orderId": "otro"}}},
            {"id": "01HXYZTXN1234567890ABCDE01"},
        ]
        cases = [{"items": [dict(self.row, **bad)], "nextToken": None} for bad in bad_rows]
        cases += [{}, {"items": [self.row]}, {"items": [], "nextToken": None},
                  {"items": [self.row], "nextToken": "otra"},
                  {"items": [self.row, self.row], "nextToken": None}, TimeoutError()]
        for case in cases:
            with self.subTest(case=case):
                self.table.item = deepcopy(saved)
                self.pey.side_effect = [case]
                self.assertEqual(self.call(caja.RELEASE), {"estado": "revision", "salidas": 0})
                self.assertEqual(self.table.item["estado"], "revision")

    def test_competing_writers(self):
        original = self.table.get_item
        with patch.object(self.table, "get_item", return_value={}):
            self.issue()
            self.assertEqual(self.call(caja.ISSUE)["estado"], "revision")
            self.pey.assert_called_once()
        self.assertEqual(self.call()["estado"], "pagado")
        snapshot = original({"pk": caja.PK}, True)
        with patch.object(self.table, "get_item", return_value=snapshot):
            self.assertEqual(self.call(caja.RELEASE)["estado"], "entregado")
            self.assertEqual(self.call(caja.RELEASE)["estado"], "revision")
        self.assertEqual(self.table.item["salidas"], 1)
        self.assertEqual(self.pey.call_count, 3)

    def test_wire(self):
        response = self.http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"amount":0.01}'
        self.assertEqual(_transport("simulado", "/ruta")["amount"], Decimal("0.01"))
        response.status = 302
        with self.assertRaises(ValueError):
            _transport("simulado", "/ruta", {})
        response.status = 201
        response.read.return_value = b'{"id":"uno","id":"dos"}'
        with self.assertRaises(ValueError):
            _transport("simulado", "/ruta", {})


_transport = caja._pey

if __name__ == "__main__":
    unittest.main()

