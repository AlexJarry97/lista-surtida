"""Pruebas sin red. El paquete web, SSM y la tienda se simulan en memoria."""

import io
import json
import sys
import unittest
import zipfile
from unittest.mock import Mock, patch

import lista


def evento(ruta="/inventario", metodo="GET", autorizado=False):
    contexto = {"http": {"method": metodo, "path": ruta}}
    if autorizado:
        contexto["authorizer"] = {"iam": {"userArn": "arn:aws:iam::000000000000:user/prueba"}}
    return {"version": "2.0", "rawPath": ruta, "routeKey": f"{metodo} {ruta}",
            "requestContext": contexto}


class ListaTest(unittest.TestCase):
    def setUp(self):
        self.config = {"SHOP": "demo.myshopify.com", "LOCATION": "123",
                       "TOKEN_PARAMETER": "/demo/token"}
        self.ssm = Mock(spec=["get_parameter"])
        self.ssm.get_parameter.return_value = {
            "Parameter": {"Name": "/demo/token", "Type": "SecureString", "Value": "solo-pruebas"}
        }
        self.aws = Mock(spec=["client"])
        self.aws.client.return_value = self.ssm
        self.tienda = Mock(spec=["leer"])
        self.tienda.leer.return_value = {"CU-R-A": {"precio": 4200, "stock": 2}}
        self.enterContext(patch.object(lista, "environ", self.config))
        self.enterContext(patch.dict(sys.modules, boto3=self.aws, catalogo_shopify=self.tienda))

    def consultar(self, peticion, estado):
        resultado = lista.handler(peticion, None)
        self.assertEqual(resultado["statusCode"], estado)
        self.assertFalse(resultado["isBase64Encoded"])
        self.assertEqual(resultado["headers"]["Cache-Control"], "no-store")
        self.assertEqual(resultado["headers"]["X-Content-Type-Options"], "nosniff")
        for privado in ("solo-pruebas", "demo.myshopify.com", "/demo/token", "detalle-interno"):
            self.assertNotIn(privado, str(resultado))
        return resultado

    def test_publicos(self):
        tipos = {"index.html": "text/html", "estilo.css": "text/css",
                 "catalogo.js": "text/javascript", "presupuesto.js": "text/javascript",
                 "tienda.js": "text/javascript", "caja.js": "text/javascript",
                 "papeleria.svg": "image/svg+xml", "demo-shopify.csv": "text/csv"}
        with zipfile.ZipFile(io.BytesIO(), "w", zipfile.ZIP_DEFLATED) as paquete:
            for nombre in tipos:
                paquete.writestr("web/" + nombre, "Útiles " + nombre)
            paquete.writestr("web/notas.txt", "detalle-interno")
            with patch.object(lista, "WEB", zipfile.Path(paquete, "web/")):
                self.consultar(evento("/notas.txt"), 404)
                for nombre, tipo in tipos.items():
                    respuesta = self.consultar(evento("/" + nombre), 200)
                    self.assertEqual(respuesta["body"], "Útiles " + nombre)
                    self.assertEqual(respuesta["headers"]["Content-Type"], tipo + "; charset=utf-8")
                    if nombre == "demo-shopify.csv":
                        self.assertEqual(respuesta["headers"]["Content-Disposition"],
                                         'attachment; filename="demo-shopify.csv"')
                inicio = self.consultar(evento("/"), 200)
                self.assertEqual(inicio, self.consultar(evento("/index.html"), 200))
                self.assertIn("connect-src 'none'", inicio["headers"]["Content-Security-Policy"])
        self.aws.client.assert_not_called()
        self.tienda.leer.assert_not_called()

    def test_recurso_ausente(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as paquete:
            with patch.object(lista, "WEB", zipfile.Path(paquete, "web/")):
                self.consultar(evento("/"), 503)
        self.aws.client.assert_not_called()

    def test_solo_rutas_y_metodos_explicitos(self):
        for ruta in ("/../lista.py", "/%2e%2e/lista.py", "//index.html", "/.env", "/README.md",
                     "/caja.js/..", "/inventario/", "/%69nventario", "/QA.json", "/web/index.html"):
            self.consultar(evento(ruta), 404)
        for ruta in ("/", "/inventario"):
            respuesta = self.consultar(evento(ruta, "POST", True), 405)
            self.assertEqual(respuesta["headers"]["Allow"], "GET")
        self.consultar(None, 400)
        self.consultar(dict(evento(autorizado=True), version="1.0"), 400)
        self.consultar(dict(evento(), rawPath=[]), 400)
        self.aws.client.assert_not_called()

    def test_iam_solo_en_la_ruta_privada(self):
        peticion = evento()
        peticion["headers"] = {"Authorization": "prueba", "userArn": "arn:aws:iam::000000000000:root"}
        for valor in (None, {}, {"iam": None}, {"iam": {"userArn": ""}}, {"iam": {"userArn": 1}},
                      {"jwt": {"claims": {"sub": "prueba"}}}):
            peticion["requestContext"]["authorizer"] = valor
            self.consultar(peticion, 403)
        self.consultar(dict(evento(autorizado=True), routeKey="GET /{proxy+}"), 403)
        self.aws.client.assert_not_called()
        self.tienda.leer.assert_not_called()

    def test_configuracion_ausente_o_invalida(self):
        for campo, valor in (("SHOP", "ejemplo.com"), ("LOCATION", "01"), ("LOCATION", "-4"),
                             ("TOKEN_PARAMETER", "/../otro"), ("TOKEN_PARAMETER", "nombre")):
            with patch.dict(self.config, {campo: valor}):
                self.consultar(evento(autorizado=True), 503)
        for campo in list(self.config):
            with patch.dict(self.config):
                del self.config[campo]
                self.consultar(evento(autorizado=True), 503)
        self.aws.client.assert_not_called()
        self.tienda.leer.assert_not_called()

    def test_parametro_no_confiable_o_inaccesible(self):
        parametro = self.ssm.get_parameter.return_value["Parameter"]
        for cambio in ({"Name": "/otra"}, {"Type": "String"}, {"Value": ""}, {"Value": "a\nb"}):
            with patch.dict(parametro, cambio):
                self.consultar(evento(autorizado=True), 503)
        self.ssm.get_parameter.side_effect = RuntimeError("detalle-interno")
        self.consultar(evento(autorizado=True), 503)
        self.tienda.leer.assert_not_called()

    def test_fallo_de_tienda(self):
        self.tienda.leer.side_effect = ValueError("detalle-interno solo-pruebas")
        self.consultar(evento(autorizado=True), 502)

    def test_lectura_con_destino_fijo(self):
        peticion = evento(autorizado=True)
        peticion["queryStringParameters"] = {"shop": "otra.myshopify.com", "location": "4"}
        respuesta = self.consultar(peticion, 200)
        self.aws.client.assert_called_once_with("ssm")
        self.ssm.get_parameter.assert_called_once_with(Name="/demo/token", WithDecryption=True)
        self.tienda.leer.assert_called_once_with("demo.myshopify.com", "solo-pruebas",
                                                "gid://shopify/Location/123")
        self.assertEqual(respuesta["headers"]["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(json.loads(respuesta["body"]), self.tienda.leer.return_value)


if __name__ == "__main__":
    unittest.main()
