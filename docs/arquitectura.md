[Inicio](../README.md) / Arquitectura · [Desarrollo y pruebas](desarrollo.md)

# Del presupuesto al mostrador

La papelería enfrenta dos límites. Puede tener una pieza sin que alcance el dinero, o tener presupuesto y carecer de existencias. El ticket conserva esa diferencia para que la familia sepa qué puede comprar después y qué conviene buscar en otro lugar.

## Una decisión que cambia tres pesos

```mermaid
flowchart TD
    L["Tercero de primaria · tope de 100 pesos"] --> C["Revisar cantidades y existencias"]
    C --> X["Agotado · queda pendiente"]
    C --> S{"¿Se autoriza un cuaderno verde?"}
    S -->|Sí| V["Uno azul y uno verde · 81 pesos"]
    S -->|Se conserva la selección| A["Dos azules · 84 pesos"]
    V --> BV["Dos lápices · total 94"]
    A --> BA["Dos lápices · total 97"]
    BV --> T["Mostrar ticket y pendientes"]
    BA --> T
    T -->|Al entregar| E["Descontar cuatro piezas del turno local"]
```

### Qué optimiza el programa

El [motor de presupuesto](../fuentes/surtido/presupuesto.js) recibe las variantes ya permitidas y disponibles. Trabaja con **centavos enteros** y admite hasta ocho renglones de una a diez piezas cada uno. Devuelve una cantidad por renglón en el mismo orden de entrada.

1. Conserva las combinaciones dentro del tope. Por cada combinación de piezas prioritarias, renglones cubiertos y piezas totales guarda el plan más barato.
2. Compara primero cuántas piezas prioritarias caben. Después prefiere cubrir más renglones y, al final, llevar más piezas.
3. Cuando los resultados y el costo empatan, favorece los primeros renglones de la lista.

Un renglón cuenta como cubierto al incluir al menos una pieza. Por eso hay que leer también las cantidades pendientes. El tope y los precios se expresan en centavos dentro del motor y en pesos al mostrar el ticket.

## Dónde termina cada sistema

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

La [pila web](../fuentes/surtido-aws/infra.cjs) usa una misma Lambda para los archivos públicos y la ruta privada de inventario. Por defecto, la consulta queda cerrada. Requiere una solicitud firmada con IAM y configuración en el servidor. El navegador de práctica solo importa archivos.

La [caja de mostrador](../fuentes/lista-privada/src/caja.py) tiene su propia pila y está cerrada por defecto. Antes de entregar, vuelve a consultar a pey y coteja el estado del pago, el importe, la moneda, el método y la referencia del pedido. Una escritura condicional en DynamoDB protege la entrega frente a intentos simultáneos. El repositorio incluye el servidor y sus pruebas. La terminal privada del operador y las credenciales quedan fuera.


| Componente | Entrada y límite | Resultado |
|---|---|---|
| [Catálogo de la pestaña](../fuentes/surtido/catalogo.js) | Archivo de ejemplo de una sucursal | Precios y existencias locales |
| [Lector de Shopify](../fuentes/surtido-conector/catalogo_shopify.py) | Productos e inventario con permisos de lectura | Consulta prevista de ocho SKU en MXN, probada con respuestas simuladas |
| [Web en AWS](../fuentes/surtido-aws/lista.py) | Recursos públicos y ruta de inventario restringida | Cotizador de práctica |
| [Pantalla de etiquetas](../fuentes/surtido/caja.js) | Simulación de la compra independiente de LS01 | Ejercicio de validación en el navegador |

## El centavo de LS01

El artículo del piloto es **una hoja digital con ocho etiquetas**. El PDF de ejemplo se distribuye también por un enlace público. En el piloto se comprueba que un pedido solo se registre una vez.

```mermaid
sequenceDiagram
    participant O as Mostrador autorizado
    participant L as Caja en AWS
    participant P as pey
    participant D as DynamoDB
    O->>L: Consultar pedido LS01
    L->>P: Verificar operación
    P-->>L: Estado y datos del cobro
    alt Falta confirmación o hay discrepancia
        L-->>O: Detener entrega
    else Coincide el pedido por un centavo
        L->>D: Registrar solo si sigue pendiente
        alt Primer registro
            D-->>L: Entrega registrada
        else Repetición
            D-->>L: Conservar el registro existente
        end
        L-->>O: Consultar el resultado de ese pedido
    end
```

El inventario escolar queda fuera de esta secuencia. La [guía de desarrollo](desarrollo.md) permite comprobar la lógica sin credenciales.
