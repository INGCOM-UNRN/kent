# Instalación

## Requisitos

| requisito | para qué | cómo verificar |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | instalar y ejecutar kent | `uv --version` |
| [GitHub CLI (`gh`)](https://cli.github.com/), con sesión iniciada | leer repositorios y PRs, incluso privados | `gh auth status` |
| Python ≥ 3.11 | lo instala uv si no está | — |

**No hace falta instalar Typst**: kent usa el paquete de Python `typst`, que ya
trae el compilador.

`gh` tiene que tener acceso de lectura a los repositorios de la organización.
Si es la primera vez:

```sh
gh auth login
```

kent no guarda ni maneja tokens: todas las consultas pasan por `gh`.

## Instalar como herramienta

Desde la carpeta del proyecto:

```sh
uv tool install .
```

Esto deja el comando `kent` disponible en cualquier carpeta. Si uv avisa que su
carpeta de binarios no está en el `PATH`, ejecutá una vez:

```sh
uv tool update-shell
```

y abrí una terminal nueva.

También se puede instalar desde un repositorio git:

```sh
uv tool install git+https://github.com/OWNER/kent
```

Para verificar:

```sh
kent --version
kent paths
```

## Actualizar

Después de modificar el código, o al actualizar el repositorio:

```sh
uv tool install --reinstall .
```

La reinstalación también hace falta si cambiás `src/kent/typst/kent.typ` o las
plantillas incluidas, porque se copian dentro del paquete instalado. Las
plantillas propias en `~/.config/kent/templates` **no** requieren reinstalar
(ver [Plantillas](plantillas.md)).

## Desinstalar

```sh
uv tool uninstall kent
```

La configuración en `~/.config/kent/` y la caché en `~/.cache/kent/` no se
borran. Para borrar la caché antes de desinstalar: `kent cache clear`.

## Usar sin instalar

Dentro de la carpeta del proyecto se puede ejecutar sin instalar:

```sh
uv run kent pdf ORG/REPO
```

## Primer uso recomendado

```sh
kent init-config --global          # crea ~/.config/kent/kent.toml
$EDITOR ~/.config/kent/kent.toml   # completar institución, materia, docente, tz
kent pdf ORG/REPO                  # probar con una entrega
```
