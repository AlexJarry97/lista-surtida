[Inicio](../README.md) / Desarrollo · [Arquitectura](arquitectura.md)

# Ensayar un turno de papelería

```sh
git clone --branch continuidad https://github.com/AlexJarry97/lista-surtida.git
cd lista-surtida
python -m http.server 8000 --directory fuentes/surtido --bind 127.0.0.1
```

Abre [el cotizador local](http://127.0.0.1:8000/). Para terminar, usa **Ctrl+C**. También puedes abrir el archivo [index.html](../fuentes/surtido/index.html) en tu equipo.

## Tres comprobaciones manuales

| Acción | Resultado que debes observar |
|---|---|
| Probar con $100 y aceptar el cambio | La cotización pasa de $97 a $94. Quedan $6 y cuatro piezas. |
| Entregar las cuatro piezas | El turno descuenta existencias de práctica al entregar. El ticket distingue faltantes y artículos fuera del presupuesto. |
| Simular un importe erróneo en Etiquetas, corregirlo y repetir el aviso | La discrepancia impide la entrega y la confirmación válida deja una sola. |

Para repetir la importación, comienza con una copia del [CSV escolar](../fuentes/surtido/demo-shopify.csv). En el renglón `CU-R-A`, usa precio `45.75` y existencia `1`. Importa y prueba la lista inicial de tercero sin tope. Espera **$130.25 MXN**. Conserva los datos originales para el siguiente ensayo.

## Pruebas automatizadas

Desde la raíz del repositorio, con Node.js y Python en el PATH, ejecuta las siguientes pruebas. Se comprobaron con Node.js 25.2.1 y Python 3.14. Usan módulos estándar y respuestas simuladas, sin cuentas de AWS, Shopify o pey.

```sh
node --test fuentes/surtido/presupuesto.test.cjs
python -B -m unittest discover -s fuentes/surtido-conector
python -B -m unittest discover -s fuentes/surtido-aws -p test_lista.py
python -B -m unittest discover -s fuentes/lista-privada
```

Son 33 pruebas. El [algoritmo de presupuesto](../fuentes/surtido/presupuesto.js) maximiza primero las piezas prioritarias, después los renglones cubiertos y luego el total de piezas. En empate, elige el menor gasto y conserva el orden de la lista. La prueba compara el resultado con una enumeración exhaustiva en 300 casos reproducibles.

### Síntesis local con AWS CDK

Con `aws-cdk-lib@2.279.0` y `constructs@10.8.1` disponibles para Node.js, ejecuta desde la raíz los dos comandos por separado.

```sh
node fuentes/surtido-aws/infra.cjs
node fuentes/lista-privada/infra.cjs
```

El primero genera `fuentes/surtido-aws/cdk.out/ListaSurtidaWebEjemplo.template.json` y ejecuta las pruebas del controlador y de la plantilla. El segundo imprime la ruta de la plantilla de caja cerrada. Ambos generan archivos locales para Lambda en Python 3.13. Ninguno despliega recursos ni inicia cobros.


## Qué sigue

1. **Validar el catálogo en una tienda de desarrollo.** Comparar los ocho SKU con una exportación de la misma sucursal. Verificar que la lectura respeta la moneda y no altera productos ni existencias.
2. **Probar la decisión de sustitución.** Comprobar en el navegador que quitar el permiso retira el cambio de color y recupera el total original antes de entregar.
3. **Medir la utilidad en una papelería.** Registrar el tiempo de cotización y los artículos reemplazados con permiso en listas ficticias equivalentes. Evitar nombres de niñas y niños.

Para proponer cambios usa datos sintéticos. Separa cualquier trabajo de integración que requiera acceso a una tienda o a una cuenta de cobro.
