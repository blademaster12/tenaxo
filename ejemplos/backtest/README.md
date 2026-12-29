# Backtester de estrategias de funding en perpetuos

Ejemplo grande y real en Tenaxo: **un backtester de estrategias de funding
para contratos perpetuos**. El programa lee un historico sintetico de
3000 pagos de funding, simula tres estrategias de cobertura, barre 200
combinaciones de umbral y comision en paralelo, y saca una tabla con las
cinco mejores.

Todo el calculo —incluida la barrida paralela— ocurre dentro de Tenaxo. El
fichero `ref.py` existe solo para la verificacion: es una referencia en
Python que replica la aritmetica `Dec` del lenguaje para confirmar que el
programa dice exactamente los numeros que debe.

## Que hay aqui

| Fichero | Que es |
| --- | --- |
| `datos/funding.csv` | 3000 filas de historico sintetico (`time_ms,exchange,symbol,rate_8h,price`). Generado, no escrito a mano. |
| `gen_datos.py` | El generador de los datos. Semilla fija: siempre produce el mismo CSV. |
| `lib/datos.tnax` | Un *snapshot* de los mismos datos, con una fila por `Int` empaquetado. Lo genera `gen_datos.py`. |
| `lib/csv.tnax` | Copia de `std/csv.tnax`, el parser de CSV de la biblioteca estandar. |
| `main.tnax` | El backtester. |
| `ref.py` | La referencia en Python, para verificar. |
| `check.py` | Compara la salida de `main.tnax` con `ref.py`. |

## Los datos

Cada fila es un pago de funding cada 8 horas, para un par (simbolo, exchange):

- `time_ms`: momento del pago, en milisegundos desde epoch.
- `exchange`: `binance`, `bybit` o `okx`.
- `symbol`: `BTC`, `ETH` o `SOL`.
- `rate_8h`: el funding de esas 8 horas, como fraccion del nocional (`0.00007077`
  es un `0.007077 %`).
- `price`: el precio en ese instante.

El funding no es ruido blanco. Cambia de **regimen** cada pocos periodos
(alcista o bajista), como en un mercado real, y dentro de un regimen se
mantiene pegado a ese sesgo. Por eso hay tramos donde cobrar el funding sin
filtro sale a cuenta y otros donde sale a perder: que es justo lo que hace
que un umbral sea una decision interesante y no un parametro decorativo.

Los precios siguen una caminata geometrica con la volatilidad de cada
simbolo, y cada exchange cotiza con su propio micro-spread.

## Como se ejecuta

```sh
# 1. genera los datos (CSV + snapshot). Es determinista.
python3 ejemplos/backtest/gen_datos.py

# 2. el backtest. Necesita `--allow write` para poder escribir en stdout.
TENAXO_LANG=es ./tenaxo.py run ejemplos/backtest/main.tnax \
    --allow write --allow read:ejemplos/backtest/datos

# 3. la verificacion: ejecuta el programa y compara con la referencia.
python3 ejemplos/backtest/check.py
```

`check.py` imprime la salida del programa y despues `backtest: igual`, con
codigo de salida 0.

> **Por que hace falta `--allow write`.** En Tenaxo escribir en la salida
> estandar es una capacidad explicita, no un efecto de barrio: hace falta
> `--allow write`. El programa computes todo y sale con codigo 0 incluso sin
> ese permiso, pero en ese caso no puede imprimir la tabla. Por eso la forma
> de verificar el ejemplo es `check.py`, que le pasa `--allow write` al
> ejecutarlo.

## Que hace el programa

### 1. Leer y verificar los datos

`main.tnax` lee `datos/funding.csv` con el parser de `std/csv.tnax` (copiado
aqui como `lib/csv.tnax`, porque el ejemplo se lee por separado) y despues
comprueba, fila a fila, que el CSV coincide con el snapshot de
`lib/datos.tnax`. Si no coinciden, el programa se para con un error: el CSV
y el snapshot tienen que salir del mismo generador.

### 2. Las tres estrategias

La posicion es de **1 unidad de nocional a precio × 1**, y se lleva el lado
que cobra. El estado se guarda por simbolo.

**Estrategia A — cobrar siempre.** Esta siempre en el lado que cobra: entra
con una comision (`fee × precio`) en la primera fila de cada simbolo y otra
cada vez que **cambia el signo** del funding. Cobra `|rate_8h| × precio` en
cada pago.

**Estrategia B — cobrar solo por encima de un umbral.** Igual que A, pero solo
cobra en las filas con `|rate_8h| > umbral`. Cada vez que cambia el estado
(`plano` → `largo`/`corto`, o un lado a otro) paga `fee × precio` de
comision.

**Estrategia C — arbitraje entre exchanges.** En cada `(time_ms, symbol)` se
toma el funding maximo y el minimo de los tres exchanges, y el precio medio.
Si `max − min > 0`, la diferencia se cobra y se pagan **dos** comisiones
(`2 × fee × precio medio`): una por abrir y otra por cerrar.

### 3. La barrida paralela

Se barre el producto cartesiano de **20 umbrales × 10 comisiones = 200
combinaciones**. Cada combinacion se evalua con `par_map`, que reparte el
trabajo entre varios hilos:

```
umbral = (i % 20) × 0.00001        fee = (i / 20) × 0.0001        i = 0..199
```

Cada evaluacion devuelve el PnL multiplicado por 100 y truncado a `Int`,
porque `par_map` solo admite `Int`, `Dec` o `Bool` como valor de retorno.
Los resultados se ordenan con `sort_by`, que es estable y usa un comparador
estricto: los empates conservan el orden del indice, tanto en Tenaxo como
en la referencia de Python.

### 4. El resultado

Las **cinco mejores** combinaciones, con su PnL, su maximo *drawdown* y su
numero de operaciones. El *drawdown* maximo es la mayor caida del PnL
acumulado desde su maximo anterior (que empieza en 0).

Despues, las estrategias A y C recalculadas **con la comision de la mejor
combinacion** de la barrida.

## La aritmetica `Dec` (y por que la referencia es en Python)

Un `Dec` de Tenaxo es un `Int64` con **12 decimales** (escala `10^12`).
Lo importante: **multiplicar y dividir truncan**, no redondean.

- `a × b` es `|a| × |b| / 10^12`, truncado.
- `a / b` se trunca a 12 decimales.

Python no hace eso por defecto: su contexto de `Decimal` usa 28 digitos
significativos y redondea. Por eso `ref.py` define su propia aritmetica
(`d_mul`, `d_div`, `d_suma`) con `ROUND_DOWN`, y formatea los numeros a mano
porque `str(Decimal)` escribe los ceros como `0E-8` mientras que `fmt_dec`
de Tenaxo escribe `0.00000000`.

El resultado son dos implementaciones independientes del mismo calculo: si
los numeros no coinciden, algo se ha equivocado.

## Detalles que conviene saber

- **El snapshot existe porque `par_map` es puro.** La funcion que se reparte
  entre hilos tiene que ser `pure`, y una funcion pura no puede leer ficheros
  (eso seria un efecto). Tenaxo tampoco tiene constantes a nivel de modulo, de
  modo que los datos tienen que vivir en un modulo importado. De ahi
  `lib/datos.tnax`: una fila por `Int`, con el simbolo, el precio y el
  funding empaquetados:

  ```
  packed = simbolo × 10^16 + (precio × 100 + 10^7) × 10^8 + (tasa × 10^8 + 10^7)
  ```

  El CSV sigue siendo la fuente de verdad que se lee y se verifica; el
  snapshot es solo la copia empaquetada que la barrida puede usar.

- **El `price` del CSV es un decimal plano.** `parse_dec` es estricto: acepta
  como mucho 12 decimales y **no** admite notacion cientifica. Por eso el
  generador escribe los precios con `format(d, "f")`.

- **El rango de comision es 0.** La mejor combinacion de la barrida sale
  siempre con `fee = 0`, y eso es lo correcto: una comision solo resta. Lo
  interesante de la barrida es ver **cuanto** cuesta cada nivel de comision
  (el PnL baja de forma monotona al subirla) y cuanto PnL se sacrifica al
  subir el umbral.

- **Sin `abs` ni `const` en Tenaxo.** `abs` se reescribe como una funcion
  propia sobre `Dec`, y las constantes viven en el propio modulo o se pasan
  como parametros.
