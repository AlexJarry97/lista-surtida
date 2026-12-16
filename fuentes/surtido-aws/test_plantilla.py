"""Verifica la plantilla sintetizada y ejecuta su index.py con respuestas ficticias."""

import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import empaquetar
from test_lista import evento

BASE = Path(__file__).resolve().parent
ARCHIVO = BASE / "cdk.out" / "ListaSurtidaWebEjemplo.template.json"
PARAMETRO = "/ejemplo/lista-surtida/shopify"
with patch.object(sys, "path", [str(BASE.parent / "surtido-conector"), *sys.path]):
    import test_catalogo_shopify as muestra


class PlantillaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plantilla = json.loads(ARCHIVO.read_bytes())
        cls.recursos = cls.plantilla["Resources"]

    def test_recursos_y_tamano(self):
        self.assertLess(ARCHIVO.stat().st_size, 51000)
        self.assertEqual(self.plantilla["Outputs"]["ApiId"]["Value"], {"Ref": "Api"})
        tipos = [r["Type"] for r in self.recursos.values()]
        self.assertCountEqual(tipos, [
            "AWS::IAM::Role", "AWS::IAM::Policy", "AWS::Lambda::Function", "AWS::Lambda::Permission",
            "AWS::ApiGatewayV2::Api", "AWS::ApiGatewayV2::Stage", "AWS::ApiGatewayV2::Integration",
            *(["AWS::ApiGatewayV2::Route"] * 10),
        ])
        fn = self.recursos["Lista"]["Properties"]
        self.assertEqual((fn["Handler"], fn["Runtime"]), ("index.handler", "python3.13"))
        self.assertEqual(set(fn["Code"]), {"ZipFile"})
        self.assertEqual(self.recursos["Proxy"]["Properties"]["PayloadFormatVersion"], "2.0")

    def test_rutas_y_limites(self):
        rutas = [r["Properties"] for r in self.recursos.values() if r["Type"].endswith("::Route")]
        publicos = {f"GET {ruta}": "NONE" for ruta in ["/", *empaquetar.PUBLICOS]}
        self.assertEqual({r["RouteKey"]: r["AuthorizationType"] for r in rutas},
                         {**publicos, "GET /inventario": "AWS_IAM"})
        etapa = self.recursos["Demo"]["Properties"]
        self.assertNotIn("AccessLogSettings", etapa)
        self.assertEqual(etapa["DefaultRouteSettings"]["ThrottlingRateLimit"], 10)
        self.assertEqual(etapa["RouteSettings"]["GET /inventario"]["ThrottlingRateLimit"], 1)
        permiso = self.recursos["DesdeEstaApi"]["Properties"]
        self.assertEqual(permiso["Principal"], "apigateway.amazonaws.com")
        self.assertTrue(permiso["SourceArn"]["Fn::Sub"].endswith(":${Api}/$default/GET/*"))

    def test_permisos_condicionales(self):
        parametros = self.plantilla["Parameters"]
        self.assertEqual(set(parametros), {"ShopDomain", "LocationId", "TokenParameter"})
        self.assertTrue(all(p["Default"] == "" for p in parametros.values()))
        self.assertEqual(parametros["TokenParameter"]["AllowedValues"], ["", PARAMETRO])
        self.assertEqual(set(self.recursos["Runtime"]["Properties"]), {"AssumeRolePolicyDocument"})
        politica = self.recursos["LecturaToken"]
        self.assertEqual(politica["Condition"], "ConTienda")
        condiciones = self.plantilla["Conditions"]["ConTienda"]["Fn::And"]
        self.assertCountEqual(condiciones, [
            {"Fn::Not": [{"Fn::Equals": [{"Ref": nombre}, ""]}]} for nombre in parametros
        ])
        self.assertEqual(politica["Properties"]["PolicyDocument"]["Statement"], [{
            "Effect": "Allow", "Action": "ssm:GetParameter",
            "Resource": {"Fn::Sub": "arn:${AWS::Partition}:ssm:us-east-2:${AWS::AccountId}:parameter" + PARAMETRO},
        }])

    def test_lambda_ensamblada(self):
        codigo = self.recursos["Lista"]["Properties"]["Code"]["ZipFile"]
        self.assertEqual(codigo, empaquetar.codigo(), "Regenerar con node infra.cjs")
        aws = Mock(spec=["client"])
        aws.client.return_value.get_parameter.return_value = {"Parameter": {
            "Name": PARAMETRO, "Type": "SecureString", "Value": muestra.TOKEN,
        }}
        self.enterContext(patch.dict(sys.modules, boto3=aws))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("Sin red")))
        with tempfile.TemporaryDirectory(dir=BASE) as temporal:
            archivo = Path(temporal) / "index.py"
            archivo.write_text(codigo, encoding="utf-8")
            handler = runpy.run_path(str(archivo))["handler"]
        transporte = Mock()
        transporte.open.return_value = muestra.respuesta(muestra.ejemplo())
        config = {}
        with patch.dict(handler.__globals__, environ=config, build_opener=lambda *args: transporte):
            for ruta in ["/", *empaquetar.PUBLICOS]:
                respuesta = handler(evento(ruta), None)
                self.assertEqual(respuesta["statusCode"], 200)
                self.assertEqual(respuesta["body"], empaquetar.recurso(ruta[1:] or "index.html"))
            self.assertEqual(handler(evento(autorizado=True), None)["statusCode"], 503)
            config.update(SHOP=muestra.TIENDA, LOCATION="731", TOKEN_PARAMETER=PARAMETRO)
            self.assertEqual(handler(evento(), None)["statusCode"], 403)
            aws.client.assert_not_called()
            respuesta = handler(evento(autorizado=True), None)
            self.assertEqual(respuesta["statusCode"], 200)
            self.assertEqual(json.loads(respuesta["body"]), {
                sku: {"precio": p, "stock": s} for sku, (_, p, s) in muestra.EJEMPLOS.items()
            })
            transporte.open.assert_called_once()


if __name__ == "__main__":
    unittest.main()
