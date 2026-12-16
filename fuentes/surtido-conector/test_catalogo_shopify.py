"""Pruebas locales. Los datos y el transporte son ficticios."""

import io
import json
from pathlib import Path
import re
import unittest
from unittest.mock import Mock, patch
from urllib.response import addinfourl

import catalogo_shopify as lector


TIENDA = "surtida-ejemplo.myshopify.com"
TOKEN = "solo-un-marcador-ficticio"
SUCURSAL = "gid://shopify/Location/731"
URL = f"https://{TIENDA}/admin/api/2026-10/graphql.json"
EJEMPLOS = {
    "CU-R-A": ("42", 4200, 2), "CU-R-V": ("39.0", 3900, 5),
    "LA-2": ("6.50", 650, 13), "CO-12": ("58.00", 5800, 4),
    "TI-13": ("27.5", 2750, 0), "GO-B": ("8", 800, 6),
    "RE-30": ("13.50", 1350, 3), "CU-C": ("46", 4600, 3),
}


def ejemplo():
    nodos = []
    for i, (sku, (precio, _, stock)) in enumerate(EJEMPLOS.items(), 1):
        nodos.append({
            "sku": sku, "id": f"gid://shopify/ProductVariant/{i}", "price": precio,
            "product": {"status": "ACTIVE"},
            "inventoryItem": {
                "id": f"gid://shopify/InventoryItem/{i}", "tracked": True,
                "inventoryLevel": {
                    "location": {"id": SUCURSAL, "isActive": True},
                    "isActive": True,
                    "quantities": [{"name": "available", "quantity": stock}],
                },
            },
        })
    return {"data": {
        "shop": {"currencyCode": "MXN", "myshopifyDomain": TIENDA},
        "productVariants": {"nodes": nodos, "pageInfo": {"hasNextPage": False}},
    }}


def respuesta(datos, *, version="2026-10", estado=200, url=URL):
    contenido = datos if isinstance(datos, bytes) else json.dumps(datos).encode()
    return addinfourl(io.BytesIO(contenido), {"X-Shopify-API-Version": version}, url, estado)


def consultar(datos, **opciones):
    transporte = Mock(return_value=respuesta(datos, **opciones))
    return lector.leer(TIENDA, TOKEN, SUCURSAL, transporte)


class CatalogoTests(unittest.TestCase):
    def setUp(self):
        bloqueo = patch("socket.getaddrinfo", side_effect=AssertionError("DNS bloqueado"))
        self.dns = bloqueo.start()
        self.addCleanup(bloqueo.stop)
        self.addCleanup(self.dns.assert_not_called)

    def test_ocho_sku_del_archivo_de_la_demo(self):
        ruta = Path(__file__).resolve().parent.parent / "surtido" / "catalogo.js"
        claves = re.findall(r"^\s*'([^']+)':\s*\[", ruta.read_text(encoding="utf-8"), re.M)
        self.assertCountEqual(claves, EJEMPLOS)
        self.assertCountEqual(claves, lector.SKUS)

    def test_una_consulta_y_salida_independiente_del_orden(self):
        datos = ejemplo()
        datos["data"]["productVariants"]["nodes"].reverse()
        transporte = Mock(return_value=respuesta(datos))
        salida = lector.leer(TIENDA, TOKEN, SUCURSAL, transporte)
        self.assertEqual(salida, {k: {"precio": p, "stock": s}
                                  for k, (_, p, s) in EJEMPLOS.items()})
        transporte.assert_called_once()
        solicitud, = transporte.call_args.args
        self.assertEqual(solicitud.full_url, URL)
        self.assertEqual(solicitud.get_method(), "POST")
        self.assertEqual(solicitud.get_header("X-shopify-access-token"), TOKEN)
        self.assertNotIn(TOKEN.encode(), solicitud.data)
        cuerpo = json.loads(solicitud.data)
        self.assertNotIn("mutation", cuerpo["query"])
        self.assertIn('quantities(names: ["available"])', cuerpo["query"])
        self.assertIn("inventoryLevel(locationId: $sucursal)", cuerpo["query"])
        self.assertEqual(cuerpo["variables"]["sucursal"], SUCURSAL)
        self.assertCountEqual(cuerpo["variables"]["buscar"].split(" OR "),
                              [f'sku:"{s}"' for s in EJEMPLOS])

    def test_configuracion_se_rechaza_antes_de_enviar(self):
        for campo, valores in {
            "tienda": ["https://" + TIENDA, TIENDA + ".invalid", "a.b.myshopify.com",
                       TIENDA + ":443", "a@" + TIENDA, TIENDA + "/", "-a.myshopify.com"],
            "sucursal": ["731", SUCURSAL + "\n", "gid://shopify/Location/0", None],
            "token": ["", "abc def", "\r\nX: 1", None],
        }.items():
            for valor in valores:
                args = dict(tienda=TIENDA, token=TOKEN, sucursal=SUCURSAL)
                args[campo] = valor
                transporte = Mock()
                with self.subTest(campo=campo, valor=valor):
                    with self.assertRaises(lector.CatalogoInvalido):
                        lector.leer(**args, transporte=transporte)
                    transporte.assert_not_called()

    def test_ninguna_redireccion_http(self):
        for estado in (301, 302, 303, 307, 308):
            destino = "https://otra.myshopify.com/otra-ruta"
            redireccion = addinfourl(io.BytesIO(), {"Location": destino}, URL, estado)
            redireccion.msg = "Redirect"
            with self.subTest(estado=estado), patch(
                "urllib.request.HTTPSHandler.https_open", return_value=redireccion
            ) as enviar:
                with self.assertRaises(lector.CatalogoInvalido):
                    lector.leer(TIENDA, TOKEN, SUCURSAL)
                enviar.assert_called_once()
                self.assertTrue(redireccion.closed)

    def test_valores_actuales_de_la_respuesta_sin_reemplazar_por_la_demo(self):
        datos = ejemplo()
        nodo = datos["data"]["productVariants"]["nodes"][0]
        nodo["price"] = "0.01"
        nodo["inventoryItem"]["inventoryLevel"]["quantities"][0]["quantity"] = 0
        self.assertEqual(consultar(datos)["CU-R-A"], {"precio": 1, "stock": 0})

    def test_errores_externos_sin_conservar_el_secreto(self):
        transporte = Mock(side_effect=TimeoutError(TOKEN))
        with self.assertRaises(lector.CatalogoInvalido) as fallo:
            lector.leer(TIENDA, TOKEN, SUCURSAL, transporte)
        self.assertNotIn(TOKEN, repr(fallo.exception))
        self.assertIsNone(fallo.exception.__context__)
        self.assertIsNone(fallo.exception.__cause__)
        transporte.assert_called_once()

    def test_respuesta_inaceptable(self):
        for opcion in ({"version": "2027-01"}, {"estado": 401}, {"estado": 429},
                       {"url": URL + "/otra"}):
            with self.subTest(opcion=opcion), self.assertRaises(lector.CatalogoInvalido):
                consultar(ejemplo(), **opcion)
        for datos in (b"{", b"\xff", b'{"data":null}', b" " * 131073, None,
                      b'{"data":{},' + json.dumps(ejemplo()).encode()[1:],
                      {**ejemplo(), "errors": [{"message": TOKEN}]},
                      {**ejemplo(), "extensions": {"search": [{"warnings": ["error"]}]}}):
            with self.assertRaises(lector.CatalogoInvalido) as fallo:
                consultar(datos)
            self.assertNotIn(TOKEN, str(fallo.exception))

    def test_un_solo_dato_invalido_descarta_el_catalogo_completo(self):
        for ruta, valores in {
            "shop.currencyCode": ["USD", "mxn", None],
            "shop.myshopifyDomain": ["otra.myshopify.com"],
            "productVariants.pageInfo.hasNextPage": [True, 0, None],
            "productVariants.nodes": [[], ejemplo()["data"]["productVariants"]["nodes"][:-1]],
            "n.sku": ["CU-R-V", "cu-r-a", "CU-R-A ", None, "OTRO"],
            "n.id": ["gid://shopify/ProductVariant/2", None],
            "n.product.status": ["DRAFT", "ARCHIVED"],
            "n.price": [0, 1.5, False, None, "0", "01", "-1", "1.005", "2e1", "21474836.48"],
            "i.id": ["gid://shopify/InventoryItem/2", None],
            "i.tracked": [False, 1],
            "i.inventoryLevel": [None],
            "l.isActive": [False, 1],
            "l.location.id": [SUCURSAL + "0"],
            "l.location.isActive": [False, None],
            "l.quantities": [[], None, [{"name": "available", "quantity": 2}] * 2],
            "q.name": ["on_hand", "committed"],
            "q.quantity": [-1, 2**31, True, "1", 1.0, None],
        }.items():
            for valor in valores:
                datos = ejemplo()
                n = datos["data"]["productVariants"]["nodes"][0]
                i = n["inventoryItem"]
                l = i["inventoryLevel"]
                origen = dict(datos["data"], n=n, i=i, l=l, q=l["quantities"][0])
                *pasos, campo = ruta.split(".")
                for paso in pasos:
                    origen = origen[paso]
                origen[campo] = valor
                with self.subTest(ruta=ruta, valor=valor), self.assertRaises(lector.CatalogoInvalido):
                    consultar(datos)


if __name__ == "__main__":
    unittest.main()
