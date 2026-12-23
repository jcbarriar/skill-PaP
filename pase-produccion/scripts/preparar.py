"""Prepara un pase local desde Git. Python 3.10+, sin dependencias externas."""
import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
from shlex import quote
import subprocess
import sys
from tempfile import TemporaryDirectory


def require(ok, message):
    if not ok:
        raise ValueError(message)


def relative(name):
    parts = name.split("/")
    require(all(p not in ("", ".", "..") and not p.endswith((" ", "."))
                and p.lower() != ".git" and not Path(p).is_reserved() for p in parts)
            and not re.search(r'[\\:\x00-\x1f]', name), f"Ruta no válida: {name!r}")
    return PurePosixPath(name)


def git(repo, *args):
    proc = subprocess.run(["git", "--no-replace-objects", "--literal-pathspecs",
                           "-C", repo, *args], capture_output=True)
    require(not proc.returncode, proc.stderr.decode("utf-8", "replace").strip()
            or f"Git no pudo ejecutar {args[0]}")
    return proc.stdout


def commit(repo, ref):
    return git(repo, "rev-parse", "--verify", "--end-of-options",
               ref + "^{commit}").decode().strip()


def selected_commits(args):
    """Resuelve selectores puntuales sin ampliar la selección a toda la rama."""
    repo = args.repo
    explicit = list(dict.fromkeys(commit(repo, ref) for ref in args.commits))
    if not args.rama:
        require(not args.issues, "Indica --rama para buscar los requerimientos.")
        return explicit

    tip = commit(repo, args.rama)
    print(f"Historial de {args.rama}: {tip}")
    wanted = set()
    for issue in args.issues:
        require(re.fullmatch(r"#?[0-9]+", issue), f"Requerimiento inválido: {issue}")
        wanted.add("#" + issue.removeprefix("#"))

    found = set()
    pending = set(explicit)
    selected = []
    # Con hashes explícitos también pueden interesar commits sin ningún #.
    filters = [] if explicit else ["--grep=#"]
    log = git(repo, "log", "--reverse", "--topo-order", "--no-notes", "-z",
              "--format=%H%x00%B", *filters, tip, "--").split(b"\0")
    for oid, message in zip(log[::2], log[1::2]):
        sha = oid.decode("ascii")
        tags = set(re.findall(r"#[0-9]+\b", message.decode("utf-8", "replace")))
        matches = tags & wanted
        if not matches and sha not in pending:
            continue
        reason = sorted(matches)
        if sha in pending:
            reason.append("hash explícito")
            pending.remove(sha)
        found.update(matches)
        selected.append(sha)
        print(f"{', '.join(reason)} -> {sha}")
        if matches and tags - wanted:
            print("Revisar otras referencias del mismo commit:", ", ".join(sorted(tags - wanted)))
    missing = sorted(wanted - found) + sorted(pending)
    require(not missing, f"Sin coincidencia en {args.rama}: {', '.join(missing)}")
    return selected


def changes(args, production):
    repo = args.repo
    if args.rama and not (args.issues or args.commits):
        end = commit(repo, args.rama)
        if args.base:
            start = commit(repo, args.base)
        else:
            require(production and args.destino == repo,
                    "Indica --base para comparar la rama con su origen.")
            bases = git(repo, "merge-base", "--all", production, end).decode().split()
            require(len(bases) == 1, "Indica una --base inequívoca.")
            start = bases[0]
        git(repo, "merge-base", "--is-ancestor", start, end)
        return [(start, end)]

    require(not args.base, "--base solo se usa con una rama sin filtros.")
    spans = []
    for end in selected_commits(args):
        parents = git(repo, "show", "-s", "--format=%P", end).decode().split()
        require(len(parents) == 1, f"{end} requiere elegir una base explícita con --rama y --base.")
        start = parents[0]
        if spans and spans[-1][1] == start:
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    return spans


def blob(repo, rev, name):
    entry = git(repo, "ls-tree", "-z", "--full-tree", rev, "--", name)
    if not entry:
        return None
    meta, actual = entry.rstrip(b"\0").split(b"\t", 1)
    mode, kind, oid = meta.split()
    require(actual.decode() == name and mode in (b"100644", b"100755") and kind == b"blob",
            f"Revisar el tipo de archivo de {name} en {rev}.")
    return git(repo, "cat-file", "blob", oid.decode())


def local_file(root, name):
    path = root
    for part in relative(name).parts:
        path = path / part
        require(not path.is_symlink() and path.resolve().is_relative_to(root),
                f"Enlace en la copia de producción: {path}")
        if not path.exists():
            return None
        require(part in {p.name for p in path.parent.iterdir()}, f"Revisar mayúsculas en {path}")
    require(path.is_file(), f"No es un archivo: {path}")
    return path.read_bytes()


def merge(name, current, base, final, approved):
    if current == final or current == base:
        return final
    if current is None:
        require(name in approved, f"{name} falta en producción. Confirmar como --nuevo o excluir.")
        return final
    require(base is not None, f"Alta que ya existe en producción: {name}")
    require(all(b"\0" not in data for data in (current, base, final)),
            f"Binario divergente: {name}")
    # Una copia de producción en CRLF puede proceder de blobs Git en LF.
    # Si la convención de origen es estable, conservar la de producción.
    def newline(data):
        if b"\n" not in data:
            return None
        if b"\r\n" not in data:
            return b"\n"
        return b"\r\n" if b"\n" not in data.replace(b"\r\n", b"") else None

    src, dst = newline(base), newline(current)
    if src and dst and src != dst and newline(final) == src:
        base, final = base.replace(src, dst), final.replace(src, dst)
        if current == base:
            return final
    with TemporaryDirectory() as tmp:
        for filename, data in zip(("prod", "base", "final"), (current, base, final)):
            (Path(tmp) / filename).write_bytes(data)
        proc = subprocess.run(["git", "merge-file", "-p", "prod", "base", "final"],
                              cwd=tmp, capture_output=True)
        require(proc.returncode == 0,
                f"Conflicto en {name}. Revisar producción, base y cambio antes de continuar.")
        return proc.stdout


@dataclass
class File:
    original: bytes | None
    result: bytes | None
    packed: str = ""


def collect(args, production):
    files = {}
    overrides = {}
    for name, path in args.resolver:
        require(name not in overrides, f"Resolución duplicada: {name}")
        overrides[name] = Path(path).read_bytes()
    prefix = str(relative(args.prefijo_origen)) + "/" if args.prefijo_origen else ""
    errors = []
    for start, end in changes(args, production):
        print(f"Origen {start} -> {end}")
        diff = git(args.repo, "diff", "--raw", "-z", "--no-renames", "--no-ext-diff",
                   "--ignore-submodules=none", start, end, "--").split(b"\0")[:-1]
        for meta, raw in zip(diff[::2], diff[1::2]):
            source = raw.decode()
            if not source.startswith(prefix):
                print("Fuera del módulo:", source)
                continue
            name = source[len(prefix):]
            if name.lower().endswith(".sql") or name in args.excluir:
                print("Excluido:", source)
                continue
            relative(name)
            before, after, _, _, status = meta[1:].split()
            if (status not in (b"A", b"M") or after not in (b"100644", b"100755")
                    or (status == b"M" and before != after)
                    or (status == b"A" and after == b"100755")):
                errors.append(f"Requiere revisión de baja, renombre, permisos o tipo: {source}")
                continue
            if name not in files:
                dest = args.prefijo_destino + name
                old = (blob(args.destino, production, dest) if production
                       else local_file(args.copia_prod, dest))
                files[name] = File(old, old)
            file = files[name]
            if name in overrides:
                file.result = overrides[name]
                continue
            base = blob(args.repo, start, source) if status == b"M" else None
            final = blob(args.repo, end, source)
            require(final is not None, f"No se pudo leer {source}")
            try:
                file.result = merge(name, file.result, base, final, args.nuevo)
            except ValueError as exc:
                errors.append(str(exc))
    require(not errors, "\n".join(errors))
    unused = (set(overrides) | set(args.nuevo)) - files.keys()
    require(not unused, f"Rutas sin cambio seleccionado: {sorted(unused)}")
    for name, file in files.items():
        data = file.result
        if data is not None and b"\0" not in data:
            require(not re.search(rb"(?m)^(?:<{7}|>{7}|\|{7})(?:[ \r\n]|$)", data),
                    f"Marcadores de conflicto en {name}")
            require(not data.startswith(b"version https://git-lfs.github.com/spec/"),
                    f"Puntero Git LFS sin materializar: {name}")
        if file.original:
            require(not file.original.startswith(b"version https://git-lfs.github.com/spec/"),
                    f"Backup Git LFS sin materializar: {name}")
    return {name: file for name, file in sorted(files.items()) if file.original != file.result}


def flatten(files, scripts):
    paths = [relative(name) for name in files]
    counts = Counter(s.casefold() for p in paths for s in
                     ("/".join(p.parts[i:]) for i in range(len(p.parts))))
    reserved = {s.casefold() for s in scripts} | {"backup"}
    used = set(reserved)
    dirs = set()
    for path, file in zip(paths, files.values()):
        for n in range(1, len(path.parts) + 1):
            candidate = "/".join(path.parts[-n:])
            if counts[candidate.casefold()] == 1 or n == len(path.parts):
                break
        key = candidate.casefold()
        parents = {str(p).casefold() for p in PurePosixPath(key).parents}
        require(key not in used | dirs and not parents & used,
                f"Colisión al empaquetar {path}. Revisar rutas y mayúsculas.")
        used.add(key)
        dirs.update(parents)
        file.packed = candidate


def shell(files, folder, server, rollback):
    lines = [
        "#!/bin/sh",
        "set -eu",
        f"# Ejecutar desde el directorio que contiene {folder}/",
        'fallar() { echo "Revisar archivo ausente o distinto: $1" >&2; exit 1; }',
        'archivo() { [ -f "$1" ] && [ ! -L "$1" ] || fallar "$1"; }',
        "",
    ]
    has_replacements = any(f.original is not None for f in files.values())
    if has_replacements and not rollback:
        lines.extend([
            'mismo_contenido() {',
            '    cmp -s "$1" "$2" || diff --binary --strip-trailing-cr -q -- "$1" "$2" >/dev/null',
            '}',
            '',
        ])
    if has_replacements:
        lines.extend([
            'verificar() {',
            '    archivo "$1"',
            '    archivo "$2"',
        ])
        if not rollback:
            lines.extend([
                '    archivo "$3"',
                '    if ! mismo_contenido "$2" "$1"; then',
                '        echo "Aviso: el archivo del servidor difiere del respaldo y será reemplazado: $2" >&2',
                '        diff --binary --strip-trailing-cr -u -- "$1" "$2" >&2 || [ "$?" -eq 1 ] || fallar "$2"',
                '    fi',
            ])
        lines.extend([
            '}',
            '',
        ])
    has_new = any(f.original is None for f in files.values())
    if has_new:
        lines.extend([
            'alta() {',
            '    archivo "$1"',
            '    dir="${2%/*}"',
            '    while [ -n "$dir" ]; do',
            '        [ ! -L "$dir" ] || fallar "$dir"',
            '        dir="${dir%/*}"',
            '    done',
            '    [ ! -L "$2" ] || fallar "$2"',
        ])
        if rollback:
            lines.extend([
                '    [ -e "$2" ] || return 0',
                '    archivo "$2"',
                '    cmp -s "$2" "$1" || fallar "$2"',
                '    if [ "$3" = retirar ]; then',
                '        rm -- "$2"',
                '    fi',
            ])
        else:
            lines.append('    [ ! -e "$2" ] || fallar "$2"')
        lines.extend([
            '}',
            '',
        ])
    dirs = set()
    copies = []
    removals = []
    for name, file in files.items():
        deploy = quote(f"{folder}/{file.packed}")
        backup = quote(f"{folder}/backup/{file.packed}")
        dest = quote(f"{server}/{name}")
        if file.original is None:
            lines.append(f"alta {deploy} {dest} verificar")
            if rollback:
                removals.append(f"alta {deploy} {dest} retirar")
                continue
            dirs.add(quote(str(PurePosixPath(server, name).parent)))
        elif rollback:
            lines.append(f"verificar {backup} {dest}")
        else:
            lines.append(f"verificar {backup} {dest} {deploy}")
        source = backup if rollback else deploy
        copies.append(f"cp {source} {dest}")
    lines.append("")
    lines.extend(f"mkdir -p -- {d}" for d in sorted(dirs))
    lines.extend(copies)
    lines.extend(removals)
    label = "Rollback" if rollback else "Despliegue"
    lines.append(f'echo "{label} finalizado correctamente."')
    return ("\n".join(lines) + "\n").encode("utf-8")


def package(args, files):
    stem = f"{args.modulo}_{args.fecha}"
    folder = "deploy_" + stem
    deploy, rollback = folder + ".sh", "backup_" + stem + ".sh"
    flatten(files, (deploy, rollback))
    target = args.salida.resolve() / folder
    print(f"Paquete {target} -> {args.servidor}")
    payload = {}
    backups = 0
    for name, file in files.items():
        payload[file.packed] = file.result
        if file.original is not None:
            payload["backup/" + file.packed] = file.original
            backups += 1
        kind = "M" if file.original is not None else "A"
        print(f"{kind} {file.packed} -> {name}")
    added = len(files) - backups
    print(f"{backups} reemplazo{'s' if backups != 1 else ''} con backup, "
          f"{added} alta{'s' if added != 1 else ''}.")
    payload[deploy] = shell(files, folder, args.servidor, False)
    payload["backup/" + rollback] = shell(files, folder, args.servidor, True)
    if args.sql:
        require(folder + ".sql" not in payload, "Colisión de SQL")
        payload[folder + ".sql"] = args.sql.read_bytes()
    if args.plan:
        return
    require(not target.exists() and not target.is_symlink(), f"Ya existe {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / folder
        for name, data in payload.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(data)
            if name in (deploy, "backup/" + rollback):
                path.chmod(0o755)
        actual = {p.relative_to(stage).as_posix(): sha256(p.read_bytes()).digest()
                  for p in stage.rglob("*") if p.is_file()}
        require(actual == {k: sha256(v).digest() for k, v in payload.items()},
                "El inventario o los hashes del paquete no coinciden.")
        stage.rename(target)
    print("Inventario y SHA-256 verificados. Validar ambos .sh con sh -n.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Raíz del repositorio origen")
    parser.add_argument("--rama", help="Rama de búsqueda o revisión final del intervalo sin filtros")
    parser.add_argument("--issues", nargs="+", action="extend", default=[],
                        help="IDs de requerimientos en --rama, por ejemplo 67215 62331")
    parser.add_argument("--commits", nargs="+", action="extend", default=[],
                        help="Hashes completos o abreviados, opcionalmente filtrados por --rama")
    parser.add_argument("--base", help="Ancestro inicial excluido del intervalo")
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument("--produccion", help="Referencia Git con la versión desplegada")
    dest.add_argument("--copia-prod", type=Path, help="Directorio con los archivos de producción")
    parser.add_argument("--destino", type=Path, help="Otro repositorio para --produccion")
    parser.add_argument("--prefijo-origen", help="Limitar a esta subcarpeta y quitar su prefijo")
    parser.add_argument("--prefijo-destino", default="", help="Subcarpeta en la fuente de backup")
    parser.add_argument("--modulo", required=True)
    parser.add_argument("--fecha", required=True, help="AAAAMMDD o AAAA-MM-DD")
    parser.add_argument("--servidor", required=True, help="Raíz Linux de las rutas seleccionadas")
    parser.add_argument("--salida", type=Path, required=True, help="Directorio padre del pase")
    parser.add_argument("--excluir", action="append", default=[], metavar="RUTA")
    parser.add_argument("--nuevo", action="append", default=[], metavar="RUTA",
                        help="Permitir como alta una modificación ausente en producción")
    parser.add_argument("--resolver", action="append", nargs=2, default=[], metavar=("RUTA", "ARCHIVO"),
                        help="Resultado final revisado para la ruta, en lugar de fusionarla")
    parser.add_argument("--sql", type=Path, help="Adjunto SQL explícito, sin ejecutar")
    parser.add_argument("--plan", action="store_true", help="Mostrar inventario sin crear el paquete")
    args = parser.parse_args()
    require(args.rama or args.commits or args.issues, "Indica --rama o --commits.")
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", args.modulo), "Identificador de módulo inválido")
    require(re.fullmatch(r"\d{8}|\d{4}-\d{2}-\d{2}", args.fecha), "Fecha inválida")
    args.fecha = datetime.strptime(args.fecha.replace("-", ""), "%Y%m%d").strftime("%Y%m%d")
    args.servidor = args.servidor.rstrip("/")
    require(args.servidor.startswith("/"), "Falta la ruta Linux absoluta del módulo")
    relative(args.servidor[1:])
    if args.prefijo_destino:
        args.prefijo_destino = str(relative(args.prefijo_destino)) + "/"
    if args.sql:
        require(args.sql.suffix.lower() == ".sql" and args.sql.is_file(), "Adjunto SQL inválido")
    args.repo = args.repo.resolve()
    require(not (args.destino and args.copia_prod), "--destino requiere --produccion")
    args.destino = (args.destino or args.repo).resolve()
    if args.copia_prod:
        args.copia_prod = args.copia_prod.resolve()
        require(args.copia_prod.is_dir(), "Copia de producción inexistente")
        production = None
    else:
        production = commit(args.destino, args.produccion)
    for root in {args.repo, args.destino}:
        require(not git(root, "rev-parse", "--show-prefix").strip(), f"Usar la raíz de Git: {root}")
    print("Producción:", production or args.copia_prod)
    files = collect(args, production)
    require(files, "Sin cambios efectivos para desplegar.")
    package(args, files)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(f"Pase detenido. {exc}")
