# Backtester de estrategias de funding en perpetuos

Ejemplo grande y real en Tenaxo: **un backtester de estrategias de funding
para contratos perpetuos**. El programa simula tres estrategias de cobertura
sobre 3000 pagos de funding, barre 200 combinaciones de umbral y comision en
paralelo, y saca una tabla con las cinco mejores.

Todo el calculo —incluida la barrida paralela— ocurre dentro de Tenaxo. El
fichero `ref.py` existe solo para la verificacion: es una referencia en
Python que replica la aritmetica `Dec` del lenguaje para confirmar que el
programa dice exactamente los numeros que debe.

## Que hay aqui

| Fichero | Que es |
| --- | --- |
| `datos/funding.csv` | 3000 filas de historico sintetico (`time_ms,exchange,symbol,rate_8h,price`). Generado, no escrito a mano. |
| `gen_datos.py` | El generador de los datos. Semilla fija: siempre produce el mismo CSV. |
| `lib/datos.tnax` | Un modulo de Tenaxo con el mismo CSV incrustado como texto. Lo genera `gen_datos.py`. |
| `lib/csv.tnax` | Copia de `std/csv.tnax`, el parser de CSV de la biblioteca estandar. |
| `main.tnax` | El backtester. |
| `ref.py` | La referencia en Python, para verificar. |
| `check.py` | Compara la salida de `main.tnax` con `ref.py`. |

## Como se ejecuta

```sh
# 1. genera los datos (CSV + modulo con el CSV incrustado). Es determinista.
python3 ejemplos/backtest/gen_datos.py

# 2. el backtest. No hace falta ningun --allow.
TENAXO_LANG=es ./tenaxo.py run ejemplos/backtest/main.tnax

# 3. la verificacion: ejecuta el programa y compara con la referencia.
python3 ejemplos/backtest/check.py
```

`check.py` imprime la salida del programa y despues `backtest: igual`, con
codigo de salida 0.

> **Por que no hace falta `--allow write`.** El programa **no** declara
> `use io`: sus datos vienen incrustados en el modulo `lib/datos.tnax`, asi que
> no toca el sistema de ficheros en tiempo de ejecucion y puede imprimir con
> `print`. Con `use io`, `print` no existe (K087) y escribir en stdout
> necesitaria `--allow write`. El camino incrustado es el que sigue
> `ejemplos/funding.tnax`, que tambien lleva su CSV dentro.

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
simbolo, y cada exchange cotiza con su propio micro-spread: ese spread entre
exchanges es lo que da lugar al arbitrage de la estrategia C.

El CSV del disco y el CSV incrustado en el modulo los escribe el mismo
generador con la misma semilla. `check.py` comprueba que son identicos, para
que no puedan divergir sin que se note.

## Que hace el programa

### 1. Leer el CSV

`main.tnax` lee el CSV incrustado en `lib/datos.tnax` con el parser de
`std/csv.tnax` (copiado aqui como `lib/csv.tnax`, porque el ejemplo se lee
por separado) y convierte cada fila en un `Fila { simbolo, tasa, precio }`.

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

### 3. La equity y el drawdown

La **equity** de una estrategia es la suma acumulada del funding cobrado menos
las comisiones pagadas. El **maximo drawdown** es la mayor caida de esa equity
desde su maximo anterior (que empieza en 0). Se lleva en cada paso, no solo al
final: una estrategia que gana mucho y luego lo pierde tiene drawdown aunque
termine con PnL positivo.

### 4. La barrida paralela

Se barre el producto cartesiano de **20 umbrales × 10 comisiones = 200
combinaciones**. Cada combinacion se evalua con `par_map`, que reparte el
trabajo entre varios hilos:

```
umbral = (i % 20) × 0.00001        fee = (i / 20 + 1) × 0.0001        i = 0..199
```

La comision va de `0.0001` a `0.0010` del nocional por operacion: **ninguna
comision es gratis**, que es como es en un exchange de verdad. (Con una
rejilla que incluyera el cero, la mejor combinacion seria siempre la de
comision cero y la barrida no decidiria nada.)

Desde v0.7, `par_map` admite lambdas puras que **capturan** listas, textos,
Maps y structs (los hilos solo las leen). Por eso la lambda de la barrida
puede usar directamente la lista de filas:

```
par_map(indices, pure fn(i: Int) -> Dec {
    return estrategia_b(filas, umbral_de(i), fee_de(i)).pnl
})
```

El programa hace **ademas** la misma barrida en serie con `map` y compara los
dos resultados, linea a linea. El programa imprime
`par_map == map: true` cuando coinciden: es la comprobacion de que el reparto
en hilos no cambia ni un numero.

Los resultados se ordenan con `sort_by`, que es estable y usa un comparador
estricto: los empates conservan el orden del indice, tanto en Tenaxo como en
la referencia de Python.

### 5. El resultado

Las **cinco mejores** combinaciones, con su PnL, su maximo drawdown y su
numero de operaciones. Despues, las estrategias A y C recalculadas **con la
comision de la mejor combinacion** de la barrida.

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

- **El CSV va incrustado por una razon concreta.** `main.tnax` no usa `use io`
  (para poder imprimir con `print` sin capacidades), y un programa sin `use io`
  no puede leer ficheros. Ademas, incrustar el CSV sigue el camino de
  `ejemplos/funding.tnax`, que ya lo hacia. El texto va partido en trozos de
  50 filas, cada uno en su linea del fuente, porque un literal de un solo
  renglon de 130 kB no es comodo de leer ni de revisar en un diff.

- **El `price` del CSV es un decimal plano.** `parse_dec` es estricto: acepta
  como mucho 12 decimales y **no** admite notacion cientifica. Por eso el
  generador escribe los precios con `format(d, "f")`.

- **Sin `abs` ni `const` en Tenaxo.** `abs` se reescribe como una funcion
  propia sobre `Dec`, y las constantes viven en el propio modulo o se pasan
  como parametros.

- **La estrategia C puede perder dinero, y con estos datos lo pierde a partir
  de una comision de `0.0002`.** No es un error: el arbitraje entre exchanges
  cobra `(max − min) × precio` una vez y paga `2 × fee × precio` en
  comisiones. Con un spread entre exchanges de unos 3 bp, la comision de ida
  y vuelta se come el margen en cuanto pasa de `0.0001`. Es exactamente el
  tipo de resultado que un backtester sirve para ver.
