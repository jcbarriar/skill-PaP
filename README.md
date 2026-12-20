# Pase a producción con Codex

`$pase-produccion` prepara una carpeta con los archivos nuevos y de reemplazo, los originales de producción en `backup/` y dos scripts Bash para desplegar y revertir el pase. Puedes seleccionar los cambios por requerimiento, hash de commit, rama o rango de Git.

**La preparación es local.** La skill no se conecta al servidor ni ejecuta el despliegue o el SQL.

## Instalación

Necesitas Codex, Git y Python 3.10 o posterior. El generador usa la biblioteca estándar de Python. Para validar los scripts necesitas Bash. En Windows puedes usar Git Bash.

### Desde Codex

Copia este mensaje en Codex. El enlace apunta a la carpeta que contiene `SKILL.md`.

```text
$skill-installer Instala la skill desde https://github.com/jcbarriar/skill-PaP/tree/main/pase-produccion
```

En el siguiente turno, escribe `$pase-produccion` para invocarla. Puedes comprobar la instalación sin generar archivos con este mensaje.

```text
$pase-produccion Comprueba si tengo Git, Python y Bash disponibles y dime qué datos necesitas para preparar un pase. No generes el paquete.
```

### Instalación manual

1. [Descarga el ZIP de la rama main](https://github.com/jcbarriar/skill-PaP/archive/refs/heads/main.zip) y descomprímelo.
2. Copia la carpeta [pase-produccion](pase-produccion/) completa dentro de `~/.codex/skills/`. En Windows, abre `%USERPROFILE%\.codex\skills\` desde el Explorador. Si configuraste `CODEX_HOME`, usa la carpeta `skills` de esa ubicación.
3. Comprueba que la ruta final sea `skills/pase-produccion/SKILL.md` y que `agents/` y `scripts/` estén junto a ese archivo. Abre una conversación nueva en Codex.

## Preparar un pase

Comprueba que las referencias locales estén actualizadas y que la versión elegida para el respaldo coincida con lo instalado en el servidor. En este ejemplo, desarrollo y producción son dos repositorios locales distintos. Sustituye los datos de ejemplo por los de tu módulo.

```text
$pase-produccion Prepara el pase del módulo ventas para el 23/12/2026.

Busca los requerimientos #12345 y #12346 en la rama main de C:/proyectos/ventas.
La rama main de C:/proyectos/gitlab/ventas representa producción.
La ruta del módulo en el servidor es /var/www/html/ventas/.
Guarda el paquete en C:/pases/.
```

Para revisar la selección antes de generar archivos, añade «Muéstrame solo el plan». Codex te indicará los commits y las rutas afectadas.

### Otras formas de seleccionar cambios

Conserva los demás datos del ejemplo y cambia la frase que indica qué buscar en el repositorio de desarrollo.

| Selección | Ejemplo |
| --- | --- |
| Commits concretos | Usa los commits `a1b2c3d` y `e4f5a6b` de `C:/proyectos/ventas`. |
| Requerimiento y commit | En la rama `main` de `C:/proyectos/ventas`, incluye `#12345` y también el commit `e4f5a6b`. |
| Rama completa | En `C:/proyectos/ventas`, toma los cambios de `feature/descuentos` desde su base `a1b2c3d`. |
| Rango | En `C:/proyectos/ventas`, usa el rango `a1b2c3d..e4f5a6b`. El primer commit queda excluido. |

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

Revisa el resumen de Codex, los destinos de las copias y las validaciones pendientes. Transfiere la carpeta completa en modo binario para conservar los bytes originales. Ambos scripts requieren Bash y `cmp` en el servidor y se ejecutan **desde la carpeta que contiene el paquete**.

**Despliegue**, cuando corresponda aplicar el pase

```bash
bash deploy_ventas_20261223/deploy_ventas_20261223.sh
```

**Rollback**, solo si necesitas restaurar los originales

```bash
bash deploy_ventas_20261223/backup/backup_ventas_20261223.sh
```

Antes de copiar, el despliegue compara cada archivo del servidor con su respaldo y verifica que las altas no existan. Si hay diferencias, incluso de finales de línea, revisa la versión de producción antes de reintentar. **El rollback es manual y conserva los archivos nuevos.**

Consulta [SKILL.md](pase-produccion/SKILL.md) para ver cómo trabajar con una copia local de producción, rutas distintas entre repositorios o conflictos de fusión.
