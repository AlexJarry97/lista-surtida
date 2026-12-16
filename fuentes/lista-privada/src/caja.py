"""Lista Surtida LS01 de un centavo. API Gateway HTTP v2 con AWS_IAM."""

import base64
from decimal import Decimal
from http.client import HTTPSConnection
import json
import os
import re
import struct
import time
import uuid


PK = "caja#ejemplo"
LIFE = 360
ISSUE = "POST /caja/emitir"
CHECK = "POST /caja/estado"
RELEASE = "POST /caja/entregar"


def _response(state, count=0, image=None, code=200):
    body = {"estado": state, "salidas": count}
    if image is not None:
        body["imagen"] = image
    return {
        "statusCode": code,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(body),
    }


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _invalid(_):
    raise ValueError


def _object(data):
    value = json.loads(data, object_pairs_hook=_unique, parse_float=Decimal,
                       parse_constant=_invalid)
    if not isinstance(value, dict):
        raise ValueError
    return value


def _window():
    until = os.getenv("UNTIL", "")
    return (
        os.getenv("ENABLED") == "yes"
        and bool(os.getenv("TABLE") and os.getenv("PEY_PARAM"))
        and re.fullmatch(r"[0-9]{1,12}", until)
        and 0 < int(until) - time.time() <= 7200
    )


def _table():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["TABLE"])


def _token():
    import boto3

    item = boto3.client("ssm").get_parameter(
        Name=os.environ["PEY_PARAM"], WithDecryption=True
    )["Parameter"]
    if item["Type"] != "SecureString" or not item["Value"]:
        raise ValueError
    return item["Value"]


def _pey(token, path, payload=None):
    # Sin redirecciones ni reintentos de la emisión.
    conn = HTTPSConnection("api.pey.mx", timeout=6)
    try:
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        if payload is None:
            conn.request("GET", path, headers=headers)
            expected = 200
        else:
            headers["Content-Type"] = "application/json"
            conn.request("POST", path, json.dumps(payload), headers)
            expected = 201
        response = conn.getresponse()
        if response.status != expected:
            raise ValueError
        data = response.read(1048577)
        if len(data) > 1048576:
            raise ValueError
        obj = _object(data)
        if "error" in obj:
            raise ValueError
        return obj
    finally:
        conn.close()


def _replace(table, item, **changes):
    version = item["version"]
    updated = {**item, **changes, "version": version + 1}
    table.put_item(
        Item=updated,
        ConditionExpression="#v = :v AND pedido = :p",
        ExpressionAttributeNames={"#v": "version"},
        ExpressionAttributeValues={":v": version, ":p": item["pedido"]},
    )
    return updated


def _qr_png(image):
    """Mismo límite que la pantalla privada. Un QR sin imagen usable queda en revisión."""
    if not isinstance(image, str) or not 0 < len(image) <= 524288:
        return False
    png = base64.b64decode(image, validate=True)
    if (len(png) < 45 or not png.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            or not png.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")):
        return False
    width, height = struct.unpack(">II", png[16:24])
    return 0 < width <= 2048 and 0 < height <= 2048


def _issue(table):
    token = _token()
    if not _window() or time.time() + LIFE >= int(os.environ["UNTIL"]):
        return _response("cerrado")
    reserved = {
        "pk": PK, "version": 1, "estado": "revision", "salidas": 0,
        "pedido": uuid.uuid4().hex, "vence": int(time.time()) + LIFE,
    }
    table.put_item(Item=reserved, ConditionExpression="attribute_not_exists(pk)")
    # Si se pierde la respuesta, la reserva impide crear otro QR.
    if not _window() or time.time() + LIFE >= int(os.environ["UNTIL"]):
        return _response("revision")
    result = _pey(token, "/codi/qr", {
        "amount": 0.01, "concept": "Lista Surtida LS01", "expiration": LIFE,
        "generateImage": True, "metadata": {"orderId": reserved["pedido"]},
    })
    qr = result["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", qr):
        return _response("revision")
    reserved = _replace(table, reserved, qr=qr)
    image = result.get("qrImage")
    if not (_qr_png(image)
            and _window() and time.time() < reserved["vence"]):
        return _response("revision")
    _replace(table, reserved, estado="pendiente")
    if not _window() or time.time() >= reserved["vence"]:
        return _response("vencido")
    return _response("pendiente", image=image, code=201)


def _evaluate(result, item, release):
    rows = result["items"]
    if result["nextToken"] is not None or not isinstance(rows, list) or len(rows) > 1:
        return "revision", None
    expired = time.time() >= item["vence"]
    if not rows:
        if "tx" in item:
            return "revision", None
        return ("vencido" if expired else "pendiente"), None
    row = rows[0]
    tx = row["id"]
    if not (
        re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{26}", tx)
        and row["amount"] == Decimal("0.01")
        and row["currency"] == "MXN"
        and row["paymentMethod"] == "CODI"
        and row["metadata"]["externalMetadata"]["orderId"] == item["pedido"]
        and tx == item.get("tx", tx)
    ):
        return "revision", None
    if row["status"] == "PENDING" and item["estado"] in ("pendiente", "vencido"):
        return ("vencido" if expired else "pendiente"), tx
    if row["status"] != "PAID":
        return "revision", None
    if item["salidas"] == 1:
        return "entregado", tx
    if expired or item["estado"] == "vencido":
        return "revision", tx
    if release and item["estado"] == "pagado":
        return "entregado", tx
    return "pagado", tx


def _check(table, item, release):
    count = int(item["salidas"])
    if item["estado"] == "revision" or (release and count):
        return _response("revision", count)
    if (item["estado"] not in ("pendiente", "pagado", "entregado", "vencido")
            or (item["estado"] == "entregado") != (count == 1)
            or (item["estado"] in ("pagado", "entregado") and not item.get("tx"))
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", item["qr"])):
        return _response("revision", count)
    token = _token()
    if not _window():
        return _response("cerrado", count)
    # Solo un lector obtiene la reserva. Una interrupción deja la caja bloqueada.
    locked = _replace(table, item, estado="revision")
    result = _pey(token, "/transaction/codi/qr/" + item["qr"])
    state, tx = _evaluate(result, item, release)
    if state == "revision" or not _window():
        return _response("revision", count)
    if state in ("pagado", "entregado") and not count and time.time() >= item["vence"]:
        return _response("revision")
    updates = {"estado": state, "salidas": int(state == "entregado")}
    if tx:
        updates["tx"] = tx
    _replace(table, locked, **updates)
    if not _window() or (state == "entregado" and not count and time.time() >= item["vence"]):
        return _response("revision", updates["salidas"])
    return _response(state, updates["salidas"])


def handler(event, context):
    """La política de AWS_IAM restringe al operador. Sin invocación directa."""
    try:
        request = event["requestContext"]
        iam = request["authorizer"]["iam"]
        route = event["routeKey"]
        if not (event["version"] == "2.0" and iam["userArn"]
                and request["http"]["method"] == "POST"
                and route in (ISSUE, CHECK, RELEASE)):
            return _response("cerrado", code=403)
    except (KeyError, TypeError):
        return _response("cerrado", code=403)
    try:
        expected = {"confirmar": "UN CENTAVO"} if route == ISSUE else {}
        if (event.get("isBase64Encoded") or event.get("rawQueryString")
                or _object(event["body"]) != expected):
            return _response("error", code=400)
    except (KeyError, TypeError, ValueError, RecursionError):
        return _response("error", code=400)
    if not _window():
        return _response("cerrado")
    count = 0
    try:
        table = _table()
        item = table.get_item(Key={"pk": PK}, ConsistentRead=True).get("Item")
        if item is None:
            return _issue(table) if route == ISSUE else _response("nuevo")
        count = int(item["salidas"])
        if route == ISSUE or item["salidas"] not in (0, 1):
            return _response("revision", int(bool(count)))
        return _check(table, item, route == RELEASE)
    except Exception:
        # No propagar cuerpos del proveedor, datos del operador ni secretos.
        return _response("revision", int(bool(count)), code=503)
