'use strict';

// Recibe únicamente las piezas disponibles y las variantes ya autorizadas.
// Cada cantidad de salida corresponde al mismo renglón de entrada. Si incluye
// variantes de distinto precio, precios contiene los importes en orden de compra.
function planEscolar(lineas, topeCentavos) {
  const centavos = n => Number.isSafeInteger(n) && n >= 0;
  if (!Array.isArray(lineas)) throw new TypeError('Se esperaba una lista de artículos.');
  if (lineas.length > 8) throw new RangeError('Se admiten hasta ocho renglones.');
  if (!centavos(topeCentavos)) throw new RangeError('Tope inválido en centavos.');
  for (const linea of lineas) {
    if (typeof linea?.sku !== 'string' || !linea.sku.trim() || typeof linea.prioridad !== 'boolean') {
      throw new TypeError('Cada artículo requiere un SKU y una prioridad booleana.');
    }
    if (!Number.isInteger(linea.cantidad) || linea.cantidad < 1 || linea.cantidad > 10) {
      throw new RangeError('Cada renglón admite de una a diez piezas.');
    }
    if (!centavos(linea.precio)) throw new RangeError('Precio inválido en centavos.');
    if (linea.precios !== undefined && (!Array.isArray(linea.precios) ||
        linea.precios.length !== linea.cantidad || !Array.from(linea.precios).every(centavos))) {
      throw new RangeError('Se necesita un precio válido por pieza.');
    }
  }

  // Para cada combinación de resultados basta guardar el plan más barato.
  // Recorrer desde el final permite desempatar a favor de los primeros renglones.
  const vacio = { prioritarias: 0, cubiertos: 0, piezas: 0, costo: 0, cantidades: [] };
  let planes = [vacio];
  for (let i = lineas.length - 1; i >= 0; i--) {
    const { cantidad, precio, precios, prioridad } = lineas[i];
    const siguientes = new Map();
    for (const plan of planes) {
      let costo = plan.costo;
      for (let n = 0; n <= cantidad; n++) {
        if (n) costo += precios ? precios[n - 1] : precio;
        if (costo > topeCentavos) break;
        const prioritarias = plan.prioritarias + (prioridad ? n : 0);
        const cubiertos = plan.cubiertos + (n > 0 ? 1 : 0);
        const piezas = plan.piezas + n;
        const clave = [prioritarias, cubiertos, piezas].join('/');
        const previo = siguientes.get(clave);
        if (!previo || costo < previo.costo || (costo === previo.costo && n > previo.cantidades[0])) {
          siguientes.set(clave, { prioritarias, cubiertos, piezas, costo, cantidades: [n, ...plan.cantidades] });
        }
      }
    }
    planes = Array.from(siguientes.values());
  }

  return planes.reduce((a, b) => {
    const ventaja = b.prioritarias - a.prioritarias ||
      b.cubiertos - a.cubiertos || b.piezas - a.piezas;
    return ventaja > 0 ? b : a;
  }).cantidades;
}

globalThis.planEscolar = planEscolar;
if (typeof module !== 'undefined' && module.exports) module.exports = planEscolar;
