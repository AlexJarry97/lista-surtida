// Muestra inventada de una sola sucursal. Importes enteros en centavos.
const variantes = {
  'CU-R-A': ['Cuaderno profesional', 'Raya · azul · 100 hojas', 4200, 2, 'cuaderno'],
  'CU-R-V': ['Cuaderno profesional', 'Raya · verde · 100 hojas', 3900, 5, 'verde'],
  'LA-2': ['Lápiz de grafito', 'Núm. 2 · HB', 650, 13, 'lapiz'],
  'CO-12': ['Colores de madera', 'Caja de 12 colores', 5800, 4, 'colores'],
  'TI-13': ['Tijeras escolares', 'Punta roma · 13 cm', 2750, 0, 'tijera'],
  'GO-B': ['Goma de borrar', 'Blanca · chica', 800, 6, 'goma'],
  'RE-30': ['Regla graduada', 'Plástico · 30 cm', 1350, 3, 'regla'],
  'CU-C': ['Cuaderno cuadriculado', 'Cuadro chico · 100 hojas', 4600, 3, 'verde']
};
// SKU solicitado, cantidad y alternativa compatible opcional.
const grados = {
  1: [['CU-R-A',2,'CU-R-V'],['LA-2',4],['GO-B',2],['CO-12',1],['TI-13',1]],
  2: [['CU-R-A',3,'CU-R-V'],['LA-2',3],['CO-12',1],['GO-B',1],['TI-13',1]],
  3: [['CU-R-A',3,'CU-R-V'],['LA-2',2],['CO-12',1],['TI-13',1],['RE-30',1]],
  4: [['CU-C',2],['CU-R-A',2,'CU-R-V'],['RE-30',1],['LA-2',3],['GO-B',1]],
  5: [['CU-R-A',4,'CU-R-V'],['CU-C',2],['RE-30',1],['LA-2',2],['GO-B',1]],
  6: [['CU-C',4],['CU-R-A',3,'CU-R-V'],['RE-30',1],['LA-2',2],['TI-13',1]]
};
