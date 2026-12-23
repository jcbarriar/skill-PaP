---
name: pase-produccion
description: Prepara o revisa un pase a producción (PaP) de cualquier módulo por números de issues o requerimientos (#12345), hashes de commits, ramas o rangos Git. Genera archivos de reemplazo y altas, backup de producción y scripts de shell POSIX de despliegue y rollback.
---

# Pase a producción

Entrega el paquete local siguiendo el formato de la empresa. Preparar el pase no autoriza conectarse al servidor, desplegar, ejecutar SQL ni modificar los repositorios. Omite el documento de despliegue y los SQL por defecto.

## Delimitar el pase

- Identifica el repositorio de origen, la selección Git, el identificador del módulo, la fecha del pase, la carpeta padre de salida, la **versión realmente desplegada** y la **raíz absoluta en Linux** donde empiezan las rutas de los archivos. Usa la información del usuario y los pases del mismo módulo. Agrupa las dudas relevantes. No deduzcas la versión de producción de `HEAD`, del padre del primer commit o del nombre de una rama sin evidencia.
- Comprueba que las rutas relativas coincidan entre origen, respaldo y servidor. Revisa dependencias fuera de la selección, archivos de configuración sensibles, funcionalidades ausentes, bajas y renombres con `git diff --name-status -M`. Señala las dependencias SQL pertinentes sin incorporarlas al pase. Resuelve ambigüedades de alcance antes de empaquetar.

## Seleccionar los cambios del prompt

Acepta uno o varios identificadores separados por espacios, comas o saltos de línea. Interpreta los números con `#` como issues o requerimientos y los hashes completos o abreviados inequívocos como commits. No exijas ambos datos.

- «De main, los requerimientos #67215 y #62331» → `--rama main --issues 67215 62331`. Busca todas las menciones exactas en el título y cuerpo de los commits alcanzables desde esa rama. Si falta la rama, usa la que el contexto identifique inequívocamente o pregunta. No amplíes la búsqueda a otras ramas por tu cuenta.
- «Los commits ca8976a y d82132f» → `--commits ca8976a d82132f`. Si se especifica rama, añade `--rama` para comprobar pertenencia. Si el usuario limita un issue a hashes concretos, usa solo esos hashes y comprueba su asociación.
- «De main, #67215 y además el commit ca8976a» → `--rama main --issues 67215 --commits ca8976a`. Combina las selecciones sin duplicados. Con filtros, la rama delimita el historial. Nunca incluyas toda la rama ni commits intermedios ajenos.
- Revisa los diffs de los candidatos, en especial menciones incidentales, commits compartidos con otros issues, reversiones y merges. Si hay ambigüedad de alcance, aclárala antes de generar. Si falta una referencia o un hash es ambiguo, identifica el problema y evita entregar un pase parcial.
- Para ramas completas o rangos, identifica el punto de partida y revisa qué incorporan. En `A..B`, A queda excluido. Para incluir A usa su padre si es inequívoco. Comprueba qué cambios siguen pendientes en producción.

## Generar

Usa [scripts/preparar.py](scripts/preparar.py) con Python 3.10+ y Git. Desde otro directorio usa la ruta absoluta al script de esta skill. Ejecuta primero con `--plan`. Para selecciones puntuales fija el resultado revisado con `--commits` y los hashes completos en orden de historial o en el orden pedido, sin `--rama` ni `--issues`. Si ajustas la selección, repite el plan. Fija también producción por hash cuando corresponda. Genera sin `--plan` en un directorio final nuevo. Incluye en el resumen la correspondencia entre cada requerimiento y sus commits.

```sh
python scripts/preparar.py --repo ./sistema --rama feature/ajuste --produccion origin/produccion --modulo ventas --fecha 2026-10-07 --servidor /var/www/html/ventas/v2 --salida ./pases --plan
python scripts/preparar.py --repo ./desarrollo --rama main --issues 67215 62331 --destino ./estable --produccion main --modulo ventas --fecha 20261007 --servidor /srv/ventas --salida ./pases --plan
```

- Sin filtros, `--rama FINAL` aplica el cambio desde el ancestro común con producción en el mismo repositorio. Indica `--base INICIO` para un intervalo explícito, otra base de integración, otro repositorio o una copia local. Para un merge aislado elige explícitamente el padre correcto. `--commits` agrupa solo commits consecutivos padre-hijo y aplica los demás por separado.
- `--produccion REF` lee los blobs de Git sin conversiones de finales de línea. `--destino REPO` ubica esa referencia en otro repositorio. Si el respaldo debe reflejar archivos en disco, usa `--copia-prod DIRECTORIO` en lugar de ambas opciones. Verifica que sea una copia completa y vigente. No mezcles cambios locales de desarrollo.
- `--prefijo-origen modulos/ventas` limita el diff a ese subárbol y quita el prefijo. `--prefijo-destino v2` busca los originales bajo esa subcarpeta. Ambos son relativos a sus respectivas raíces. `--servidor` ya incluye la ruta completa hasta el inicio del árbol resultante. Verifica también lo dejado fuera.
- Cuando producción coincide con la base, el resultado debe ser idéntico al blob final. Si divergen, el generador fusiona a tres vías sobre producción y conserva su convención LF o CRLF cuando el origen usa otra de forma uniforme. Ante conflictos, compara base, cambio seleccionado y producción. Conserva lo exclusivo de producción y aplica solo los cambios pedidos en una copia temporal. Para cada ruta resuelta usa `--resolver RUTA ARCHIVO` con el resultado **final de toda la selección**. No elijas un lado completo por defecto. Consulta si hay decisiones funcionales pendientes.
- `--nuevo RUTA` permite incluir una modificación ausente en producción como alta completa tras confirmar su alcance. `--excluir RUTA` omite una ruta acordada. Son repetibles y usan rutas con `/` sin prefijo de origen. El generador detiene las bajas, los renombres con baja, los cambios de modo y los enlaces. No conviertas bajas en borrados ni omitas partes de un renombre silenciosamente.
- Solo si se pide adjuntar un SQL concreto, usa `--sql ARCHIVO.sql`. Se copia aparte y los scripts nunca lo ejecutan.

## Verificar y entregar

```text
deploy_<modulo>_<AAAAMMDD>/
  deploy_<modulo>_<AAAAMMDD>.sh
  archivos nuevos y reemplazos
  backup/
    backup_<modulo>_<AAAAMMDD>.sh
    originales de los reemplazos
```

Los nombres únicos van en la raíz de cada conjunto. Los repetidos conservan el sufijo de directorios que los distingue. El generador verifica el inventario y los SHA-256 al escribir.

1. Contrasta cada destino de los `cp` con el diff y la raíz Linux. Comprueba cobertura de fuentes, respaldo de cada reemplazo, altas sin backup, directorios nuevos y ausencia de duplicados. En el rollback, verifica que las rutas de eliminación coincidan exactamente con las altas del inventario (`A`, ausentes en producción). No elimines reemplazos, directorios ni archivos ajenos al pase. Si un alta ya no existe, omítela. Si cambió o es un enlace, detén la reversión antes de modificar archivos. Revisa las fusiones contra el original y el cambio solicitado, sin pérdidas de contenido propio, marcadores ni dependencias inadvertidas. Usa las verificaciones de sintaxis pertinentes disponibles, como `php -l` y `node --check`, sobre los archivos a desplegar.
2. Verifica LF sin BOM y ejecuta `sh -n` por separado sobre cada script, usando `sh.exe` de Git en Windows. Los scripts deben empezar con `#!/bin/sh` y usar sintaxis POSIX, sin reiniciar el proceso con otro intérprete. No ejecutes los scripts del pase para probarlos. Corrige fallos antes de declarar listo el paquete. Informa cualquier verificación pendiente.
3. Entrega la ruta, las revisiones y fuente del backup, el resumen funcional, conteos de reemplazos, altas y respaldos, exclusiones, conflictos, dependencias y resultados. Indica los dos comandos `sh deploy_…/deploy_….sh` y `sh deploy_…/backup/backup_….sh` con sus nombres reales, desde el directorio padre del paquete completo. Durante el despliegue, los reemplazos se verifican con `cmp` y GNU `diff`. Se aceptan diferencias entre LF y CRLF. Si difiere el contenido, el despliegue muestra el diff entre el respaldo y el archivo del servidor y continúa. El rollback restaura los respaldos de los reemplazos sin comparar su contenido. El rollback exige coincidencia byte por byte antes de retirar un alta. **El rollback restaura los reemplazos y elimina únicamente los archivos nuevos del pase.**
