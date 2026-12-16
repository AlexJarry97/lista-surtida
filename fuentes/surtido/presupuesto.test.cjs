'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const planEscolar = require('./presupuesto.js');
const articulo = (sku, cantidad, precio, prioridad = false) => ({ sku, cantidad, precio, prioridad });

test('exporta la misma función en Node y se carga sin módulos ni DOM en navegador', () => {
  assert.equal(globalThis.planEscolar, planEscolar);
  const navegador = {};
  vm.runInNewContext(fs.readFileSync(require.resolve('./presupuesto.js'), 'utf8'), navegador);
  assert.deepEqual([...navegador.planEscolar([articulo('LA-2', 2, 650)], 1299)], [1]);
});

test('respeta las variantes autorizadas, los centavos y la lista original', () => {
  const pedido = Object.freeze([
    articulo('CU-R-A', 2, 4200, true), articulo('CU-R-V', 1, 3900, true),
    articulo('LA-2', 1, 650), articulo('CO-12', 1, 5800), articulo('RE-30', 1, 1350)
  ].map(Object.freeze));
  assert.deepEqual(planEscolar(pedido, 20100), [2, 1, 1, 1, 1]);
  assert.deepEqual(planEscolar(pedido, 20099), [2, 1, 1, 0, 1]);
  assert.deepEqual(planEscolar(pedido, 0), [0, 0, 0, 0, 0]);
  assert.deepEqual(planEscolar([], 0), []);
});

test('las unidades prioritarias preceden a la cobertura, y la cobertura al total de piezas', () => {
  const lista = [articulo('A', 2, 5, true), articulo('B', 3, 1), articulo('C', 1, 2)];
  assert.deepEqual(planEscolar(lista, 10), [2, 0, 0]);
  assert.deepEqual(planEscolar([articulo('A', 5, 1), articulo('B', 1, 4)], 5), [1, 1]);
  assert.deepEqual(planEscolar([articulo('A', 2, 2), articulo('B', 2, 1)], 4), [1, 2]);
});

test('a igual resultado minimiza el gasto y finalmente favorece el orden de entrada', () => {
  assert.deepEqual(planEscolar([articulo('A', 1, 5), articulo('B', 1, 4)], 5), [0, 1]);
  const iguales = ['Z', 'B', 'A'].map(sku => articulo(sku, 2, 1, true));
  assert.deepEqual(planEscolar(iguales, 4), [2, 1, 1]);
  assert.deepEqual(planEscolar(iguales, 2), [1, 1, 0]);
});

test('admite el máximo de piezas, artículos gratuitos y topes enteros seguros', () => {
  const maximo = Number.MAX_SAFE_INTEGER;
  const lista = Array.from({ length: 8 }, (_, i) => articulo('A' + i, 10, 1, i % 2 === 0));
  assert.deepEqual(planEscolar(lista, 80), Array(8).fill(10));
  assert.deepEqual(planEscolar([articulo('A', 2, maximo), articulo('B', 1, 0)], maximo), [1, 1]);
});

test('dos variantes aceptadas cubren un solo tipo de útil y respetan sus precios', () => {
  const linea = { ...articulo('CU-R-A', 3, 4200), precios: [3900, 4200, 4200] };
  const lista = [linea, articulo('CO-12', 1, 5800)];
  assert.deepEqual(planEscolar(lista, 9700), [1, 1]);
  assert.deepEqual(planEscolar(lista, 9699), [2, 0]);
  assert.deepEqual(planEscolar(lista, 8099), [1, 0]);
  assert.throws(() => planEscolar([{ ...linea, precios: [3900] }], 5000), RangeError);
});

test('rechaza cantidades, importes y renglones fuera del dominio', () => {
  const a = articulo('A', 1, 1);
  for (const n of [-1, NaN, Infinity, 0.5, '2', Number.MAX_SAFE_INTEGER + 1]) {
    assert.throws(() => planEscolar([a], n), RangeError);
    assert.throws(() => planEscolar([{ ...a, precio: n }], 5), RangeError);
  }
  for (const cantidad of [0, 11, 1.5, -1, '2']) {
    assert.throws(() => planEscolar([{ ...a, cantidad }], 5), RangeError);
  }
  assert.throws(() => planEscolar(Array(9).fill(a), 5), RangeError);
  for (const entrada of [null, [null], [{ ...a, prioridad: 1 }], [{ ...a, sku: ' ' }]]) {
    assert.throws(() => planEscolar(entrada, 5), TypeError);
  }
});

// Referencia independiente: evalúa cada vector completo sin descartar planes parciales.
function enumerar(lineas, tope) {
  let mejor;
  function visitar(vector) {
    if (vector.length < lineas.length) {
      for (let n = 0; n <= lineas[vector.length].cantidad; n++) visitar([...vector, n]);
      return;
    }
    const gasto = vector.reduce((s, n, i) => s + (lineas[i].precios
      ? lineas[i].precios.slice(0, n).reduce((a, b) => a + b, 0) : n * lineas[i].precio), 0);
    if (gasto > tope) return;
    const puntos = [
      vector.reduce((s, n, i) => s + (lineas[i].prioridad ? n : 0), 0),
      vector.filter(Boolean).length,
      vector.reduce((s, n) => s + n, 0),
      -gasto,
      ...vector
    ];
    const indice = mejor && puntos.findIndex((v, i) => v !== mejor.puntos[i]);
    if (!mejor || (indice >= 0 && puntos[indice] > mejor.puntos[indice])) mejor = { vector, puntos };
  }
  visitar([]);
  return mejor.vector;
}

test('coincide con enumeración exhaustiva en 300 listas reproducibles', () => {
  for (const semilla of [17, 20261215, 982451653]) {
    let estado = semilla;
    function azar(limite) {
      estado = (Math.imul(1664525, estado) + 1013904223) >>> 0;
      return Math.floor(estado / 2 ** 32 * limite);
    }
    for (let caso = 0; caso < 100; caso++) {
      const lineas = Array.from({ length: 1 + azar(6) }, (_, i) =>
        articulo('SKU-' + i, 1 + azar(3), azar(12), azar(2) === 1));
      if (caso % 2) lineas[0].precios = Array.from({ length: lineas[0].cantidad }, () => azar(12));
      const tope = azar(1 + lineas.reduce((s, x) => s + x.precio * x.cantidad, 0));
      assert.deepEqual(planEscolar(lineas, tope), enumerar(lineas, tope),
        JSON.stringify({ semilla, caso, lineas, tope }));
    }
  }
});
