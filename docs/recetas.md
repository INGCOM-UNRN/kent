# Recetas para el docente

Flujos habituales de una cursada con GitHub Classroom. En los ejemplos, la
organización es `ORG`, los repos del TP6 se llaman `p1-2026-tp6-<alumno>` y el
login del docente es `docente1`.

## Preparar la cursada (una vez)

```sh
mkdir -p ~/cursada-2026 && cd ~/cursada-2026
kent init-config
```

Editar `kent.toml`:

```toml
template = "default"
tz = "America/Argentina/Buenos_Aires"
description = false            # oculta el mensaje automático de Classroom

[code]
# Anexar solo el trabajo del alumno: sin la biblioteca ni los documentos de la cátedra
exclude = ["libs/", "*.md", "tp.sh", ".deckard/", ".github/"]

[meta]
institucion = "Universidad Nacional"
materia = "Programación I"
docente = "Nombre Apellido"
comision = "Comisión A"
logo = "logo.png"
```

Todo lo que se ejecute dentro de `~/cursada-2026` o sus subcarpetas usa esta
configuración.

## Configuración por TP

```sh
mkdir tp6 && cd tp6
cp ../kent.toml .
```

y agregar al `tp6/kent.toml`:

```toml
enunciado = "consigna.md"      # o "repo:README.md" para tomarlo de cada entrega

[meta]
# ...lo mismo que la cursada, más:
titulo = "TP6: Tipos de datos abstractos"
```

(Los `kent.toml` no se combinan: el del TP tiene que repetir lo de la cursada.)

## ¿Cómo viene la corrección?

```sh
kent repos ORG -m '^p1-2026-tp6-'
```

Para ver solo lo pendiente:

```sh
# Todavía no comenté
kent repos ORG -m '^p1-2026-tp6-' --max-comments docente1=0

# Pedí cambios: ¿hubo commits nuevos? (ordenado por commits)
kent repos ORG -m '^p1-2026-tp6-' --verdict changes --sort commits
```

## Planilla de seguimiento

```sh
kent repos ORG -m '^p1-2026-tp6-' -f csv -o tp6.csv
```

El CSV se abre con LibreOffice o se importa en una hoja de cálculo. Tiene una
columna por persona que comentó (`comments:docente1`, `comments:ayudante1`…).

Con `jq`, por ejemplo, los repos con más de 5 comentarios del docente:

```sh
kent repos ORG -m tp6 -f json | jq -r '.[] | select(.comments.docente1 > 5) | .repo'
```

## Devolución individual

```sh
kent pdf ORG/p1-2026-tp6-alumno -v alumno="Ana Pérez" -v nota=8
```

## Devoluciones de todo el curso

Todas las aprobadas, una por PDF:

```sh
kent repos ORG -m '^p1-2026-tp6-' --verdict approved --pdf pdfs/tp6/
```

Con `-M`, el código anexado es solo el del alumno (lo que cambió en el PR), sin
la plantilla ni los archivos de gestión del repositorio:

```sh
kent repos ORG -m '^p1-2026-tp6-' --verdict approved --pdf pdfs/tp6/ -M
```

Con control fino de las opciones:

```sh
kent repos ORG -m '^p1-2026-tp6-' --verdict approved -f list -o aprobados.txt
$EDITOR aprobados.txt                     # quitar o comentar con # los que no van
kent pdf --from aprobados.txt -o pdfs/tp6/ --no-commits
```

Nombres y notas por alumno: no hay una opción para leerlos de una planilla, pero
se resuelve con un bucle:

```sh
# notas.csv: repo,alumno,nota
tail -n +2 notas.csv | while IFS=, read -r repo alumno nota; do
  kent pdf "ORG/$repo" -o pdfs/tp6/ -v alumno="$alumno" -v nota="$nota"
done
```

## Entregas sospechosas o incompletas

```sh
# Un solo commit (probablemente subieron todo junto o no entregaron)
kent repos ORG -m tp6 --max-commits 1

# Sin PR de corrección
kent repos ORG -m tp6 --without-pr

# Muchos commits: entregas con mucho trabajo iterativo
kent repos ORG -m tp6 --min-commits 10 --sort commits
```

## Trabajo con ayudantes

```sh
# Lo que corrigió el ayudante y yo no miré
kent repos ORG -m tp6 -u ayudante1 -U docente1

# Lo que nadie corrigió todavía
kent repos ORG -m tp6 --verdict none --max-comments docente1=0 --max-comments ayudante1=0

# Ranking de quién comentó más en cada entrega
kent repos ORG -m tp6 --sort user:ayudante1
```

## Archivo de fin de cursada

Con `attach = true` en `[code]`, cada PDF lleva adentro el repositorio completo
como `.zip`: el archivo de la cursada no depende de que los repositorios sigan
existiendo.


```sh
for tp in 1 2 3 4 5 6; do
  kent repos ORG -m "^p1-2026-tp$tp-" -f csv -o "archivo/tp$tp.csv" --archived
  kent repos ORG -m "^p1-2026-tp$tp-" --with-pr --archived --pdf "archivo/tp$tp/"
done
```
