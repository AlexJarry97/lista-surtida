"""Instantánea de las ocho variantes de Lista Surtida en una sucursal."""

import json
import re
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


VERSION = "2026-10"
SKUS = ("CU-R-A", "CU-R-V", "LA-2", "CO-12", "TI-13", "GO-B", "RE-30", "CU-C")
_DOMINIO = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.myshopify\.com"
_ID = r"[1-9][0-9]{0,19}"
_MAX_BYTES = 128 * 1024
_CONSULTA = """
query ListaSurtida($buscar: String!, $sucursal: ID!, $limite: Int!) {
  shop { myshopifyDomain currencyCode }
  productVariants(first: $limite, query: $buscar) {
    pageInfo { hasNextPage }
    nodes {
      id sku price
      product { status }
      inventoryItem {
        id tracked
        inventoryLevel(locationId: $sucursal) {
          isActive
          location { id isActive }
          quantities(names: ["available"]) { name quantity }
        }
      }
    }
  }
}
"""


class CatalogoInvalido(ValueError):
    """La consulta completa se descarta. El mensaje nunca incluye datos de la tienda."""


class _SinRedireccion(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _sin_duplicados(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError
    return objeto


def _consultar(tienda, token, sucursal, transporte):
    variables = {
        "buscar": " OR ".join(f'sku:"{sku}"' for sku in SKUS),
        "sucursal": sucursal,
        "limite": len(SKUS),
    }
    solicitud = Request(
        f"https://{tienda}/admin/api/{VERSION}/graphql.json",
        data=json.dumps({"query": _CONSULTA, "variables": variables}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    solicitud.add_unredirected_header("X-Shopify-Access-Token", token)
    if transporte is None:
        transporte = build_opener(ProxyHandler({}), _SinRedireccion()).open
    try:
        respuesta = transporte(solicitud, timeout=8)
    except HTTPError as error:
        error.close()
        raise
    with respuesta:
        if (respuesta.status != 200 or respuesta.geturl() != solicitud.full_url
                or respuesta.headers.get("X-Shopify-API-Version") != VERSION):
            raise ValueError
        cuerpo = respuesta.read(_MAX_BYTES + 1)
        if len(cuerpo) > _MAX_BYTES:
            raise ValueError
    return json.loads(cuerpo.decode("utf-8"), object_pairs_hook=_sin_duplicados)


def _centavos(precio):
    # Money es una cadena decimal. No redondear ni pasar por punto flotante.
    if not re.fullmatch(r"(0|[1-9][0-9]{0,7})(?:\.[0-9]{1,2})?", precio):
        raise ValueError
    pesos, _, fraccion = precio.partition(".")
    total = int(pesos) * 100 + int(fraccion.ljust(2, "0"))
    if not 1 <= total <= 2**31 - 1:
        raise ValueError
    return total


def _existencias(item, sucursal):
    nivel = item["inventoryLevel"]
    ubicacion = nivel["location"]
    if (item["tracked"] is not True or nivel["isActive"] is not True
            or ubicacion["id"] != sucursal or ubicacion["isActive"] is not True):
        raise ValueError
    cantidad, = nivel["quantities"]
    stock = cantidad["quantity"]
    if (cantidad["name"] != "available" or type(stock) is not int
            or not 0 <= stock <= 2**31 - 1):
        raise ValueError
    return stock


def _catalogo(documento, tienda, sucursal):
    if "errors" in documento:
        raise ValueError
    for busqueda in documento.get("extensions", {}).get("search", []):
        if busqueda.get("warnings"):
            raise ValueError
    datos = documento["data"]
    shop = datos["shop"]
    if shop["currencyCode"] != "MXN" or shop["myshopifyDomain"] != tienda:
        raise ValueError
    pagina = datos["productVariants"]
    nodos = pagina["nodes"]
    if pagina["pageInfo"]["hasNextPage"] is not False or len(nodos) != len(SKUS):
        raise ValueError
    resultado = {}
    identificadores = set()
    for variante in nodos:
        sku = variante["sku"]
        item = variante["inventoryItem"]
        if (sku not in SKUS or sku in resultado
                or variante["product"]["status"] != "ACTIVE"):
            raise ValueError
        for tipo, entidad in (("ProductVariant", variante), ("InventoryItem", item)):
            gid = entidad["id"]
            if gid in identificadores or not re.fullmatch(f"gid://shopify/{tipo}/{_ID}", gid):
                raise ValueError
            identificadores.add(gid)
        resultado[sku] = {
            "precio": _centavos(variante["price"]),
            "stock": _existencias(item, sucursal),
        }
    return resultado


def leer(tienda, token, sucursal, transporte=None):
    """Recibe dominio myshopify.com, token privado y GID de Location.

    Devuelve {sku: {"precio": centavos, "stock": unidades}} o lanza CatalogoInvalido.
    Solo las pruebas deben inyectar un transporte de confianza compatible con open.
    """
    if (not isinstance(tienda, str) or not re.fullmatch(_DOMINIO, tienda)
            or not isinstance(sucursal, str)
            or not re.fullmatch(f"gid://shopify/Location/{_ID}", sucursal)
            or not isinstance(token, str) or not re.fullmatch(r"[!-~]{1,4096}", token)):
        raise CatalogoInvalido("Configuración de lectura inválida.")
    try:
        documento = _consultar(tienda, token, sucursal, transporte)
    except Exception:
        # El transporte puede incluir cabeceras o el cuerpo en su excepción.
        pass
    else:
        try:
            return _catalogo(documento, tienda, sucursal)
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
        raise CatalogoInvalido("Catálogo incompleto, ambiguo o fuera de alcance.")
    raise CatalogoInvalido("No se pudo verificar la respuesta de Shopify.")
