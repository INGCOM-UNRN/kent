# Solución de problemas

## Acceso a GitHub

**`No se encontró el comando gh en el PATH`**
Instalá [GitHub CLI](https://cli.github.com/).

**`authentication required`, `Could not resolve to a Repository` o `No se encontró el PR`**
- Verificá la sesión: `gh auth status`.
- Verificá el acceso al repositorio: `gh repo view ORG/REPO`.
- En organizaciones con SSO (SAML), el token de `gh` tiene que estar autorizado
  para la organización: `gh auth refresh -h github.com -s read:org` y autorizar
  desde la web si GitHub lo pide.
- GitHub responde "no encontrado" tanto si el repositorio no existe como si no
  tenés acceso.

**`No se encontró la organización/usuario`**
Revisá el login, que va sin `@` ni URL: `kent repos INGCOM-UNRN-P1`.

**`API rate limit exceeded`**
GitHub limita las consultas por hora. Sin caché, `kent repos` gasta una
consulta cada 10 repositorios y `kent pdf` entre dos y tres por PDF (más si el
PR es muy largo); con la [caché](cache.md) solo se consulta lo que cambió.
Revisá que no estés usando `--refresh` o `--no-cache` sin necesidad, esperá a
que se renueve el cupo (`gh api rate_limit`) o trabajá con `--offline` sobre lo
ya descargado.

## `kent repos`

**No aparece un repositorio que existe**
- Puede estar archivado: agregá `--archived`.
- Si es muy reciente, puede que la búsqueda de GitHub todavía no lo indexó:
  usá `--full-scan`.
- Revisá la regex: `-m tp6` busca en cualquier parte del nombre; `-m '^tp6'`
  solo al principio. En la terminal, poné la regex entre comillas simples.

**Tarda mucho**
Si aparece "Listando todos los repositorios (puede demorar)…", la regex no
tiene un texto fijo de al menos 3 caracteres, o usa `|`. Agregá un prefijo fijo
(`-m '^p1-2026-tp6-'`). Ver [Rendimiento](repos.md#rendimiento).

**Un usuario no aparece en los filtros**
Los logins distinguen mayúsculas y minúsculas: escribilos como aparecen en la
columna *participantes*.

## `kent pdf`

**`unknown font family` (en `--keep` + `typst compile`)**
Es un aviso, no un error: la plantilla pide una lista de fuentes y Typst usa la
primera que encuentre. Ver [Fuentes](plantillas.md#fuentes).

**Un comentario se ve con caracteres raros o falta texto**
kent convierte el Markdown de GitHub a Typst; algunas construcciones poco
comunes (HTML complejo, notas al pie) se simplifican. Para revisar qué se
generó:

```sh
kent pdf ORG/REPO --keep build/
less build/main.typ
```

Si encontrás un caso que rompe la compilación, guardá el texto del comentario
para reproducirlo (ver [desarrollo](desarrollo.md#probar-cambios)).

**El PDF tiene demasiadas páginas**
Casi siempre es el anexo de código, por archivos de la cátedra (bibliotecas,
documentación, scripts). Excluilos con `exclude` en `[code]`, usá
`-M` (solo lo modificado en el PR) o `--no-code`. El árbol al principio del anexo muestra
qué se incluyó. Ver [Tamaño del PDF](pdf.md#tamaño-del-pdf).

**Un archivo no aparece en el código del repositorio**
- Coincide con un `.gitignore` del repositorio (o de una subcarpeta), o con
  `exclude` / `--code-exclude`.
- Es binario o supera `max_kb`: figura en el árbol con el motivo.
- Con `-M` / `--code-scope modified`, solo están los archivos cambiados en el PR.
- No estaba en el último commit del PR: el anexo muestra el código de ese
  commit, que en Classroom es el último que subió el alumno a `main`.

**Una línea comentada no aparece resaltada en el código**
Solo se marcan los hilos vigentes: los *Desactualizados* y los comentarios
sobre líneas borradas no tienen una línea correspondiente en el código actual.

**`N fórmula(s) LaTeX inválida(s): se muestran sin convertir`**
Esas fórmulas tienen un error de LaTeX, o usan un comando que mitex no conoce.
Se ven como código LaTeX en el PDF y el resto se convierte bien. Ver
[Matemáticas](markdown.md#matemáticas).

**`N imagen(es) no se pudieron incluir`**
Se muestran como enlace. Causas: URL `http` (no `https`), host local o
privado, más de 10 MiB, formato que no es imagen, sin conexión, o un adjunto
privado que GitHub no entrega con el token de `gh`. Ver
[Imágenes](markdown.md#imágenes).

**Un texto con `$` se convirtió en fórmula**
GitHub y kent interpretan `$…$` como fórmula si no hay espacios junto a los
`$`. Para evitarlo, escapá el signo: `\$`.

**El fragmento de código no muestra la línea que esperaba**
El fragmento es el del diff en el momento del comentario (igual que GitHub). Si
el comentario está *Desactualizado*, el código actual puede ser distinto. Usá
`--context` para ver más líneas previas.

**Error de la plantilla**
Los errores de Typst indican archivo y línea. Generá con `--keep build/` y
compilá con el CLI de Typst (si está instalado) para ver el mensaje completo:

```sh
typst compile --root build build/main.typ
```

Causas frecuentes:
- leer `meta.clave` cuando la clave no se configuró: usá
  `meta.at("clave", default: none)`;
- olvidar devolver `doc` al final de `conf`;
- referenciar un archivo que no está en la carpeta de la plantilla.

**`No se encontró el logo`**
La ruta de `logo` es relativa a la carpeta del `kent.toml`. Revisala con
`kent paths`.

**Un campo `{...}` hace fallar el PDF**
En `[meta]` y `--var`, las llaves indican campos del PR (`{autor}`, `{repo}`…).
Para una llave literal escribí `{{` o `}}`. Ver
[Valores con datos del PR](configuracion.md#valores-con-datos-del-pr).

## Caché

**El PDF o el listado no muestran un cambio reciente**
Los datos tienen hasta 10 minutos (`ttl`) sin revalidar, y la edición de un
comentario existente no siempre se detecta. Usá `--max-age 0s` para revalidar
o `--refresh` para descargar todo de nuevo. Ver [Caché local](cache.md).

**`… no está en la caché; ejecutá una vez sin --offline`**
Con `--offline` solo se usa lo ya descargado. Ejecutá el mismo comando una
vez con conexión y sin `--offline`.

**Un repositorio nuevo no aparece en `kent repos`**
El listado de repositorios se guarda una hora (`list_ttl`). Usá `--refresh`.

**La caché ocupa mucho espacio**
`kent cache info` muestra el tamaño; `kent cache clear --older-than 30d`
borra lo viejo.

## Instalación

**Cambié `kent.typ` o una plantilla incluida y no se nota**
La versión instalada usa su propia copia: `uv tool install --reinstall .`.
