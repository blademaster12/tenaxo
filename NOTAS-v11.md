# v0.11 — funciones obsoletas con aviso (W001)

Una fn puede marcar que está obsoleta con una sentencia al principio de su cuerpo, como
`requires(...)`/`ensures(...)`:

```
fn vieja(x: Int) -> Int {
    deprecated("usa nueva(); se quita en 0.13")
    return x + 1
}
```

- El texto tiene que ser un literal sin interpolación (si no: error nuevo **K038**); solo una
  `deprecated(...)` por fn. `deprecated` es nombre reservado (K011 si choca con una fn o un tipo).
- Cada **llamada** a esa fn (también desde otro módulo con `import`, y como valor pasado a
  `map`/`filter`) escribe en stderr un aviso: `ARCHIVO:LINEA:COL: aviso W001: 'f' está obsoleta: <texto>`
  (en inglés: `warning W001: 'f' is deprecated: <texto>`). Un aviso por sitio de llamada.
- La compilación sigue y el programa funciona igual: el **C generado es idéntico** al de la misma
  fn sin la sentencia `deprecated(...)`.
- Opción nueva `--deny-warnings` (en `check`, `run`, `build` y `test`): si hubo algún aviso, se
  imprimen y el código de salida es 1 (en `run`/`build` no se ejecuta ni se escribe nada).
- `tenaxo check --json` añade `"warnings": [{"code","file","line","col","message"}]` cuando hay
  avisos (el campo no está si no hay ninguno).
- `tenaxo doc` muestra «**Obsoleta:** <texto>» bajo la firma; `tenaxo fmt` conserva la sentencia.
