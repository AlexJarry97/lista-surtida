"""Lista Surtida en HTTP API v2. Demo pública e inventario privado de solo lectura."""

import json
import re
from os import environ
from pathlib import Path


WEB = Path(__file__).with_name("web")
PUBLICOS = {
    "/index.html": "text/html",
    "/estilo.css": "text/css",
    "/catalogo.js": "text/javascript",
    "/caja.js": "text/javascript",
    "/papeleria.svg": "image/svg+xml",
    "/presupuesto.js": "text/javascript",
    "/tienda.js": "text/javascript",
    "/demo-shopify.csv": "text/csv",
}
CABECERAS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
        "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def respuesta(estado, texto, tipo="text/plain", **extra):
    return {
        "statusCode": estado,
        "headers": {**CABECERAS, "Content-Type": tipo + "; charset=utf-8", **extra},
        "body": texto,
        "isBase64Encoded": False,
    }


def inventario():
    tienda = environ.get("SHOP", "")
    sucursal = environ.get("LOCATION", "")
    nombre = environ.get("TOKEN_PARAMETER", "")
    cerrado = respuesta(503, "Inventario no disponible")
    if not (
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.myshopify\.com", tienda)
        and re.fullmatch(r"[1-9][0-9]{0,19}", sucursal)
        and re.fullmatch(r"(?:/[A-Za-z0-9_.-]+)+", nombre)
        and not {".", ".."}.intersection(nombre.split("/"))
    ):
        return cerrado

    # La configuración y el parámetro proceden del operador, nunca de la solicitud.
    try:
        import boto3

        parametro = boto3.client("ssm").get_parameter(Name=nombre, WithDecryption=True)["Parameter"]
        if parametro["Name"] != nombre or parametro["Type"] != "SecureString":
            return cerrado
        token = parametro["Value"]
        if not re.fullmatch(r"[!-~]+", token):
            return cerrado
    except Exception:
        return cerrado

    try:
        from catalogo_shopify import leer

        datos = leer(tienda, token, "gid://shopify/Location/" + sucursal)
        return respuesta(200, json.dumps(datos, allow_nan=False), "application/json")
    except Exception:
        return respuesta(502, "No se pudo consultar el inventario")


def objeto(valor):
    return valor if isinstance(valor, dict) else {}


def handler(event, context):
    evento = objeto(event)
    ruta = evento.get("rawPath")
    solicitud = objeto(evento.get("requestContext"))
    if evento.get("version") != "2.0" or not isinstance(ruta, str):
        return respuesta(400, "Solicitud inválida")
    if objeto(solicitud.get("http")).get("method") != "GET":
        return respuesta(405, "Método no permitido", Allow="GET")
    if ruta == "/inventario":
        # API Gateway verifica la firma IAM. Solo aceptar su contexto en la ruta protegida.
        iam = objeto(objeto(solicitud.get("authorizer")).get("iam"))
        actor = iam.get("userArn")
        if (evento.get("routeKey") != "GET /inventario"
                or not isinstance(actor, str) or not actor.startswith("arn:")):
            return respuesta(403, "Acceso denegado")
        return inventario()

    if ruta == "/":
        ruta = "/index.html"
    if ruta not in PUBLICOS:
        return respuesta(404, "Recurso no disponible")
    try:
        texto = (WEB / ruta[1:]).read_bytes().decode("utf-8")
    except (OSError, UnicodeError, KeyError):
        return respuesta(503, "Recurso no disponible")
    extra = {}
    if ruta == "/demo-shopify.csv":
        extra["Content-Disposition"] = 'attachment; filename="demo-shopify.csv"'
    return respuesta(200, texto, PUBLICOS[ruta], **extra)
