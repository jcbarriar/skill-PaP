# Pase a producción desde Git

[**Descargar la última versión en ZIP**](https://github.com/jcbarriar/skill-PaP/archive/refs/tags/v1.0.0.zip)

La skill `pase-produccion` prepara una carpeta con los archivos nuevos y de reemplazo, los originales de producción en `backup/` y dos scripts de shell POSIX para desplegar y revertir el pase. Puedes usarla con un asistente que tenga acceso a tus repositorios locales o directamente desde la terminal.

**La preparación es local.** El generador no se conecta al servidor ni ejecuta el despliegue o el SQL.

## Empezar desde el ZIP

1. Descarga el ZIP desde el enlace superior o desde **Code → Download ZIP** en GitHub y descomprímelo en tu equipo.
2. Abre la carpeta extraída que contiene este `README.md`. Dentro encontrarás `pase-produccion/`. Conserva esa carpeta completa, ya que las instrucciones de `SKILL.md` utilizan el generador de `scripts/`.
3. Abre una terminal en esa misma carpeta. Necesitas **Git** y **Python 3.10 o posterior**. Para validar los scripts necesitas **sh**. En Windows puedes usar el ejecutable sh.exe incluido en Git para Windows.

Comprueba las versiones y abre la ayuda del generador. Si tu equipo usa `python3` o `py`, sustituye `python` por ese comando. No necesitas instalar paquetes de Python adicionales.

```sh
git --version
python --version
python pase-produccion/scripts/preparar.py --help
```

## Preparar un pase

Elige una de las dos opciones. Los ejemplos usan dos repositorios locales distintos, uno de desarrollo y otro que refleja producción. Sustituye las rutas, las ramas, los requerimientos, el módulo y la fecha por los de tu pase. Comprueba que las referencias locales estén actualizadas y que el respaldo corresponda a la versión instalada en el servidor.

### Opción 1 · Con un asistente

Abre la carpeta extraída en tu asistente. Debe poder leer los dos repositorios, ejecutar Git y Python y escribir en la carpeta de salida. Si admite importar skills, selecciona la carpeta `pase-produccion/`. Si solicita un ZIP con `SKILL.md` en la raíz, comprime el **contenido** de esa carpeta.

También puedes indicarle directamente qué archivo debe leer. Copia y adapta este mensaje.

```text
Lee pase-produccion/SKILL.md y sigue sus instrucciones para preparar
el pase del módulo ventas del 23/12/2026.

Busca los requerimientos #12345 y #12346 en la rama main de C:/proyectos/ventas.
La rama main de C:/proyectos/gitlab/ventas representa producción.
La ruta del módulo en el servidor es /var/www/html/ventas/.
Guarda el paquete en C:/pases/.
Primero muéstrame el plan con los commits y archivos afectados.
```

Tras revisar el plan, pídele que genere y valide el paquete con los mismos commits.

### Opción 2 · Desde la terminal

Desde la carpeta que contiene este `README.md`, ejecuta el siguiente ejemplo en PowerShell. En Linux o macOS, ajusta las rutas locales y usa la terminal de tu equipo.

```sh
python pase-produccion/scripts/preparar.py --repo "C:/proyectos/ventas" --rama main --issues 12345 12346 --destino "C:/proyectos/gitlab/ventas" --produccion main --modulo ventas --fecha 20261223 --servidor /var/www/html/ventas/ --salida "C:/pases/" --plan
```

Con `--plan` se muestran los commits, las rutas y los totales sin crear el paquete. `M` identifica un reemplazo y `A` un archivo nuevo.

Para generar el paquete con las versiones que acabas de revisar, repite el comando con tres cambios.

1. Sustituye `--rama main --issues 12345 12346` por `--commits` seguido de los hashes completos en el orden mostrado.
2. Sustituye `--produccion main` por `--produccion` seguido del hash de producción.
3. Quita `--plan`. Si la carpeta del pase ya existe, elige otra ubicación de salida para conservar la anterior.

### Cómo elegir los cambios

| Qué pedir al asistente | Selección equivalente en la terminal |
| --- | --- |
| Los requerimientos `#12345` y `#12346` de `main` | `--rama main --issues 12345 12346` |
| Solo los commits `a1b2c3d` y `e4f5a6b` | `--commits a1b2c3d e4f5a6b` |
| El requerimiento `#12345` y además el commit `e4f5a6b` de `main` | `--rama main --issues 12345 --commits e4f5a6b` |
| La rama `feature/descuentos` desde su base `a1b2c3d` | `--rama feature/descuentos --base a1b2c3d` |
| El rango `a1b2c3d..e4f5a6b`, excluyendo el primer commit | `--base a1b2c3d --rama e4f5a6b` |

La búsqueda de `#12345` revisa el título y el cuerpo de los commits de la rama indicada. Un requerimiento puede abarcar varios commits. Si un commit coincide con varias referencias, se aplica una sola vez. Si falta alguna referencia o un hash abreviado es ambiguo, resuélvelo antes de continuar.

## Qué recibes

El ejemplo genera `C:/pases/deploy_ventas_20261223/`. Si el cambio reemplaza `Precio.php` y agrega `descuento.js`, el paquete queda así.

```text
deploy_ventas_20261223/
├── deploy_ventas_20261223.sh
├── Precio.php
├── descuento.js
└── backup/
    ├── backup_ventas_20261223.sh
    └── Precio.php
```

Solo los reemplazos tienen respaldo. Si hay nombres repetidos, se conservan las subcarpetas necesarias para distinguirlos. El documento de despliegue y los SQL quedan fuera por defecto. Puedes pedir que se adjunte un SQL específico.

## Antes de desplegar

Revisa los archivos de reemplazo, los respaldos y las rutas de destino. Desde la carpeta de salida (`C:/pases/` en el ejemplo), comprueba la sintaxis de ambos scripts sin ejecutarlos.

```sh
sh -n deploy_ventas_20261223/deploy_ventas_20261223.sh
sh -n deploy_ventas_20261223/backup/backup_ventas_20261223.sh
```

Transfiere la carpeta completa en modo binario para conservar los bytes originales. Ejecuta ambos scripts **desde la carpeta que contiene el paquete**. Durante el despliegue, los reemplazos se verifican con `cmp` y, si los bytes difieren, con GNU `diff` para aceptar diferencias exclusivamente entre LF y CRLF. Si cambia el contenido de un reemplazo, el despliegue muestra el diff entre el respaldo y el archivo del servidor y continúa. El rollback restaura los respaldos de los reemplazos sin comparar su contenido y exige coincidencia byte por byte antes de retirar un alta.

Usa siempre `sh` para el despliegue y el rollback, como indica el manual. Los scripts se detienen si falla una copia.

**Despliegue**, cuando corresponda aplicar el pase

```sh
sh deploy_ventas_20261223/deploy_ventas_20261223.sh
```

**Rollback**, solo si necesitas deshacer el pase

```sh
sh deploy_ventas_20261223/backup/backup_ventas_20261223.sh
```

Antes de copiar, el despliegue compara cada archivo del servidor con su respaldo y verifica que las altas no existan. Si hay diferencias, incluso de finales de línea, revisa la versión de producción antes de reintentar.

**El rollback es manual. Restaura los reemplazos desde `backup/` y elimina únicamente los archivos nuevos del pase.** En el ejemplo, restaura `Precio.php` y elimina `descuento.js`. Conserva los directorios y los demás archivos del servidor.

Si un archivo nuevo ya no existe, el rollback lo omite. Si cambió desde el despliegue o es un enlace simbólico, la comprobación previa detiene el rollback antes de restaurar o borrar archivos. Conserva el paquete completo para que el script pueda comparar los contenidos.

Consulta [SKILL.md](pase-produccion/SKILL.md) para ver cómo trabajar con una copia local de producción, rutas distintas entre repositorios o conflictos de fusión.
