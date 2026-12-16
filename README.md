# Lista Surtida

¿Qué útiles caben en $100 si los cuadernos van primero? Lista Surtida ayuda a una familia y a la papelería a decidir qué llevar hoy, qué dejar para después y qué falta en tienda. Trabaja en pesos mexicanos y pide el grado escolar, sin nombres de estudiantes.

[Probar la demo](https://fu4qgs0gbi.execute-api.us-east-2.amazonaws.com/) · [Ver el video y la prueba de caja desde 1:10](https://alexjarry97.github.io/lista-surtida/) · [Descargar las ocho etiquetas en PDF](https://alexjarry97.github.io/lista-surtida/etiquetas.pdf)

## Prueba con $100

Abre la demo en una pestaña nueva o abre [`fuentes/surtido/index.html`](fuentes/surtido/index.html) directamente en tu navegador. La cotización funciona sin servidor. Los enlaces al video y al PDF requieren conexión.

1. Pulsa **Probar con $100**. La lista de tercero de primaria da prioridad a los cuadernos. Dos cuadernos azules y dos lápices suman **$97.00**.
2. Marca **Acepto el cambio** para permitir un cuaderno verde. El total baja a **$94.00** por las mismas cuatro piezas. Quedan $6.00. El ticket distingue los artículos que rebasan el presupuesto de las tijeras agotadas.
3. Pulsa **Iniciar compra en caja**, **Simular confirmación CoDi** y **Entregar 4 piezas**. El inventario de práctica cambia al entregar. En **Entregas** puedes consultar el detalle y los pendientes.
4. Abre **Etiquetas con CoDi** para ensayar una operación aparte. Prueba un importe incorrecto, confirma el centavo simulado y repite el aviso. Debe seguir apareciendo una sola entrega.

**La demo pública simula los cobros.** El video muestra la prueba real de mostrador por **$0.01 MXN** para la hoja de etiquetas LS01. Los $94 corresponden únicamente a la cotización de útiles. El PDF es público y se puede abrir directamente.

## Catálogo y Shopify

En **Catálogo de Shopify**, importa [el CSV de ejemplo](fuentes/surtido/demo-shopify.csv). Puedes cambiar en una copia el precio de `CU-R-A` a `45.75` y su existencia a `1`. Al importar esa copia, la lista inicial de tercero, sin límite de presupuesto, debe sumar **$130.25**.

El importador admite CSV y JSON de una sucursal, de hasta 1 MB. Ambos formatos se probaron con datos de ejemplo. El CSV usa precios en pesos. El JSON es un objeto con los ocho SKU del [catálogo](fuentes/surtido/catalogo.js), cada uno con `precio` en centavos y `stock` en piezas. Por ejemplo, el registro del cuaderno azul es `"CU-R-A": {"precio": 4200, "stock": 2}`.

La importación se procesa en el navegador. Cada catálogo guarda su turno en `sessionStorage` de la pestaña. Las entregas de práctica no crean pedidos, alteran el checkout ni descuentan inventario en Shopify.

**Estado de la integración al 15 de diciembre de 2026.** La versión `lista-surtida-piloto-01` está activa en Shopify Dev Dashboard con los permisos de lectura `read_products` y `read_inventory`. Falta instalar la app en una tienda y validar la lectura en vivo. El [conector](fuentes/surtido-conector/catalogo_shopify.py) se probó con respuestas simuladas de Admin GraphQL. Su consulta comprueba la moneda MXN, los ocho SKU y las existencias disponibles de la sucursal.

## Arquitectura

```mermaid
flowchart TD
    Web["HTTP API y Lambda de web e inventario"] -->|GET público| Demo["Cotizador en el navegador"]
    CSV["CSV de productos"] -->|Importación local| Demo
    JSON["JSON de ocho variantes"] -->|Importación local| Demo
    Demo --> Turno["Presupuesto, inventario y entregas de práctica en la pestaña"]

    Cliente["Cliente autorizado"] -->|GET /inventario con IAM| Web
    Web -. Requiere instalación en tienda .-> Shopify["Shopify Admin GraphQL"]
    Web -. Salida prevista del lector .-> JSON

    subgraph Caja["Caja de mostrador independiente"]
        Operador["Operador autorizado"] -->|HTTP API con IAM| Pago["Lambda de caja"]
        Pago <-->|Emisión y consulta CoDi| Pey["pey"]
        Pago <-->|Reserva y entrega única| DDB["DynamoDB"]
    end
```

La [pila web](fuentes/surtido-aws/infra.cjs) usa una misma Lambda para los archivos públicos y la ruta privada de inventario. Por defecto, la consulta queda cerrada. Requiere una solicitud firmada con IAM y configuración en el servidor. El navegador de práctica solo importa archivos.

La [caja de mostrador](fuentes/lista-privada/src/caja.py) tiene su propia pila y está cerrada por defecto. Antes de entregar, vuelve a consultar a pey y coteja el estado del pago, el importe, la moneda, el método y la referencia del pedido. Una escritura condicional en DynamoDB protege la entrega frente a intentos simultáneos. El repositorio incluye el servidor y sus pruebas. La terminal privada del operador y las credenciales quedan fuera.

## Pruebas locales

Desde la raíz del repositorio, con Node.js y Python en el PATH, ejecuta las siguientes pruebas. Se comprobaron con Node.js 25.2.1 y Python 3.14. Usan módulos estándar y respuestas simuladas, sin cuentas de AWS, Shopify o pey.

```sh
node --test fuentes/surtido/presupuesto.test.cjs
python -B -m unittest discover -s fuentes/surtido-conector
python -B -m unittest discover -s fuentes/surtido-aws -p test_lista.py
python -B -m unittest discover -s fuentes/lista-privada
```

Son 33 pruebas. El [algoritmo de presupuesto](fuentes/surtido/presupuesto.js) maximiza primero las piezas prioritarias, después los renglones cubiertos y luego el total de piezas. En empate, elige el menor gasto y conserva el orden de la lista. La prueba compara el resultado con una enumeración exhaustiva en 300 casos reproducibles.

### Síntesis local con AWS CDK

Con `aws-cdk-lib@2.279.0` y `constructs@10.8.1` disponibles para Node.js, ejecuta desde la raíz los dos comandos por separado.

```sh
node fuentes/surtido-aws/infra.cjs
node fuentes/lista-privada/infra.cjs
```

El primero genera `fuentes/surtido-aws/cdk.out/ListaSurtidaWebEjemplo.template.json` y ejecuta las pruebas del controlador y de la plantilla. El segundo imprime la ruta de la plantilla de caja cerrada. Ambos generan archivos locales para Lambda en Python 3.13. Ninguno despliega recursos ni inicia cobros.

## Componentes reutilizados

La caja adapta una base genérica previa de emisión y consulta de cobros CoDi, control de entrega, infraestructura CDK y pruebas. Para Lista Surtida se configuró el artículo LS01 y su operación independiente de mostrador. El cotizador, el ejemplo escolar y la lectura de variantes se pueden probar por separado. Las pruebas de navegador usan Playwright para Python y Chrome.
