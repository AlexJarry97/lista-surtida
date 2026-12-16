![Lista de útiles marcada a lápiz y cuaderno de espiral](docs/portada.svg)

# Lista Surtida

¿Qué útiles caben en $100 si los cuadernos van primero? Lista Surtida ayuda a una familia y a la papelería a decidir qué llevar hoy, qué dejar para después y qué falta en tienda. Trabaja en pesos mexicanos y pide el grado escolar, sin nombres de estudiantes.

[Probar la demo](https://fu4qgs0gbi.execute-api.us-east-2.amazonaws.com/) · [Ver el video y la prueba de caja desde 1:10](https://alexjarry97.github.io/lista-surtida/) · [Descargar las ocho etiquetas en PDF](https://alexjarry97.github.io/lista-surtida/etiquetas.pdf)

## Prueba con $100

Abre la demo en una pestaña nueva o abre [`fuentes/surtido/index.html`](fuentes/surtido/index.html) directamente en tu navegador. La cotización funciona sin servidor. Los enlaces al video y al PDF requieren conexión.

1. Pulsa **Probar con $100**. La lista de tercero de primaria da prioridad a los cuadernos. Dos cuadernos azules y dos lápices suman **$97.00**.
2. Marca **Acepto el cambio** para permitir un cuaderno verde. El total baja a **$94.00** por las mismas cuatro piezas. Quedan $6.00. El ticket distingue los artículos que rebasan el presupuesto de las tijeras agotadas.
3. Pulsa **Simular compra en caja**, **Simular confirmación CoDi** y **Entregar 4 piezas**. El inventario de práctica cambia al entregar. En **Entregas** puedes consultar el detalle y los pendientes.
4. Abre **Etiquetas con CoDi** para ensayar una operación aparte. Prueba un importe incorrecto, confirma el centavo simulado y repite el aviso. Debe seguir apareciendo una sola entrega.

**La demo pública simula los cobros.** El video muestra la prueba real de mostrador por **$0.01 MXN** para la hoja de etiquetas LS01. Los $94 corresponden únicamente a la cotización de útiles. El PDF es público y se puede abrir directamente.

## Catálogo y Shopify

En **Catálogo de Shopify**, importa [el CSV de ejemplo](fuentes/surtido/demo-shopify.csv). Puedes cambiar en una copia el precio de `CU-R-A` a `45.75` y su existencia a `1`. Al importar esa copia, la lista inicial de tercero, sin límite de presupuesto, debe sumar **$130.25**.

El importador admite CSV y JSON de una sucursal, de hasta 1 MB. Ambos formatos se probaron con datos de ejemplo. El CSV usa precios en pesos. El JSON es un objeto con los ocho SKU del [catálogo](fuentes/surtido/catalogo.js), cada uno con `precio` en centavos y `stock` en piezas. Por ejemplo, el registro del cuaderno azul es `"CU-R-A": {"precio": 4200, "stock": 2}`.

La importación se procesa en el navegador. Cada catálogo guarda su turno en `sessionStorage` de la pestaña. Las entregas de práctica no crean pedidos, alteran el checkout ni descuentan inventario en Shopify.

**Estado de la integración al 15 de diciembre de 2026.** La versión `lista-surtida-piloto-01` está activa en Shopify Dev Dashboard con los permisos de lectura `read_products` y `read_inventory`. Falta instalar la app en una tienda y validar la lectura en vivo. El [conector](fuentes/surtido-conector/catalogo_shopify.py) se probó con respuestas simuladas de Admin GraphQL. Su consulta comprueba la moneda MXN, los ocho SKU y las existencias disponibles de la sucursal.

## Por dónde empezar en el código

| Pregunta | Guía |
|---|---|
| ¿Por qué cambia el ticket? | [Flujo de decisión y algoritmo](docs/arquitectura.md) · [Motor](fuentes/surtido/presupuesto.js) |
| ¿Cómo llegan los precios? | [Catálogo de práctica](fuentes/surtido/catalogo.js) · [Lector de Shopify](fuentes/surtido-conector/catalogo_shopify.py) |
| ¿Qué comprueba la caja? | [Arquitectura de AWS y entrega de etiquetas](docs/arquitectura.md) · [Controlador](fuentes/lista-privada/src/caja.py) |
| ¿Cómo pruebo un cambio? | [Desarrollo, pruebas locales y próximos pasos](docs/desarrollo.md) |

## Componentes reutilizados

La caja adapta una base genérica previa de emisión y consulta de cobros CoDi, control de entrega, infraestructura CDK y pruebas. Para Lista Surtida se configuró el artículo LS01 y su operación independiente de mostrador. El cotizador, el ejemplo escolar y la lectura de variantes se pueden probar por separado. Las pruebas de navegador usan Playwright para Python y Chrome.

## Trabajar en esta rama

[Arquitectura](docs/arquitectura.md) · [Próximos pasos](docs/desarrollo.md) · [Versión del hackatón](https://github.com/AlexJarry97/lista-surtida/tree/3370671aaab300e2c9b71ba378a265ea7406b1db)

La documentación y el trabajo posterior viven en `continuidad`. Para aportar una mejora, crea una rama desde aquí y dirige la propuesta de cambio a `continuidad`. Incluye un ejemplo reproducible con datos ficticios, el resultado esperado y cómo comprobarlo sin hacer un pago.
