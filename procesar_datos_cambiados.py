"""
Flujo por cada archivo .json / .js encontrado en INPUT_ROOT
(se excluye OUTPUT_ROOT para no reprocesar lo ya generado):

  1. Leer los primeros 4 bytes del archivo.
  2. Si son "PK\x03\x04" (firma ZIP):
       a. Copiar el archivo a OUTPUT_ROOT con extension .zip
          manteniendo la misma estructura de carpetas.
       b. Abrir ese .zip y extraer TODOS los archivos que contiene
          directamente en la misma carpeta del .zip.
       c. Borrar el .zip auxiliar.
     → Resultado: queda el archivo real descomprimido.
  3. Si NO es ZIP: copiar tal cual a OUTPUT_ROOT.
"""

import os
import zipfile
import shutil
from pathlib import Path

# ── Rutas ──────────────────────────────────────────────────────────────────
INPUT_ROOT  = Path(r"C:\Users\SENA\Desktop\assets")
OUTPUT_ROOT = Path(r"C:\Users\SENA\Desktop\assets\datos_cambiados")
# ───────────────────────────────────────────────────────────────────────────

_ZIP_MAGIC = b"PK\x03\x04"


def _es_zip(ruta: Path) -> bool:
    """Devuelve True si el archivo empieza con la firma de ZIP."""
    try:
        with open(ruta, "rb") as fh:
            return fh.read(4) == _ZIP_MAGIC
    except OSError:
        return False


def _procesar(src: Path) -> tuple:
    """
    Procesa un archivo fuente y lo vuelca en OUTPUT_ROOT.
    Devuelve (True, es_zip_bool) o lanza excepcion.
    """
    rel     = src.relative_to(INPUT_ROOT)   # ruta relativa al origen
    dst_dir = OUTPUT_ROOT / rel.parent       # carpeta espejo en destino
    dst_dir.mkdir(parents=True, exist_ok=True)

    if not _es_zip(src):
        # Archivo real (JS plano, JSON plano, etc.) → copiar directamente
        shutil.copy2(src, dst_dir / src.name)
        print(f"  [COPIA]    {rel}")
        return True, False

    # ── Es un ZIP disfrazado ──────────────────────────────────────────────
    # El nombre del .zip auxiliar es el stem del archivo + ".zip"
    # Ej: "abc.8232e.json"  →  stem="abc.8232e"  →  "abc.8232e.zip"
    dst_zip = dst_dir / (src.stem + ".zip")
    shutil.copy2(src, dst_zip)

    try:
        with zipfile.ZipFile(dst_zip, "r") as zf:
            entradas = [e for e in zf.namelist() if Path(e).name]
            if not entradas:
                print(f"  [VACIO]    {rel}")
                return True, True
            for entrada in entradas:
                nombre_real = Path(entrada).name
                datos = zf.read(entrada)
                (dst_dir / nombre_real).write_bytes(datos)
                print(f"  [EXTRAIDO] {rel}  ->  {nombre_real}")
    except zipfile.BadZipFile as exc:
        print(f"  [ERROR]    {rel} — {exc}")
    finally:
        # Borrar siempre el .zip auxiliar
        if dst_zip.exists():
            dst_zip.unlink()

    return True, True


def _ya_procesado(src: Path) -> bool:
    """
    Verifica si un archivo fuente ya fue procesado en el destino.
    - Si es ZIP: chequea si los archivos extraídos ya existen en dst_dir.
    - Si no es ZIP: chequea si la copia ya existe en dst_dir.
    """
    rel     = src.relative_to(INPUT_ROOT)
    dst_dir = OUTPUT_ROOT / rel.parent

    if not _es_zip(src):
        # No es ZIP → verificar si la copia ya existe
        return (dst_dir / src.name).exists()

    # Es ZIP → leer qué archivos contiene y verificar si ya existen
    try:
        with zipfile.ZipFile(src, "r") as zf:
            for entrada in zf.namelist():
                nombre = Path(entrada).name
                if nombre and (dst_dir / nombre).exists():
                    return True  # Al menos uno ya existe
    except (zipfile.BadZipFile, OSError):
        pass

    return False


def main() -> None:
    total = extraidos = copiados = errores = saltados = 0

    # Crear la carpeta de salida si no existe, pero NO limpiarla
    # para permitir corridas incrementales
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    print(f"Origen : {INPUT_ROOT}")
    print(f"Destino: {OUTPUT_ROOT}")
    print("-" * 60)

    for dirpath, dirnames, filenames in os.walk(INPUT_ROOT, topdown=True):
        carpeta = Path(dirpath)

        # Excluir la carpeta de salida (y todo lo que hay dentro)
        if carpeta == OUTPUT_ROOT or OUTPUT_ROOT in carpeta.parents:
            dirnames.clear()   # no entrar en subcarpetas de OUTPUT_ROOT
            continue

        # Filtrar OUTPUT_ROOT de dirnames para que os.walk no intente entrar
        dirnames[:] = [
            d for d in dirnames
            if (carpeta / d).resolve() != OUTPUT_ROOT.resolve()
        ]

        for nombre in sorted(filenames):
            if Path(nombre).suffix.lower() not in {".json", ".js"}:
                continue

            src = carpeta / nombre
            total += 1

            # Verificar si ya fue procesado
            if _ya_procesado(src):
                rel = src.relative_to(INPUT_ROOT)
                print(f"  [SALTADO]  {rel}")
                saltados += 1
                continue

            try:
                _, fue_zip = _procesar(src)
                if fue_zip:
                    extraidos += 1
                else:
                    copiados += 1
            except Exception as exc:
                errores += 1
                print(f"  [ERROR]    {src.relative_to(INPUT_ROOT)} — {exc}")

    print()
    print("=" * 60)
    print(f"Total archivos encontrados : {total}")
    print(f"  Extraidos (eran ZIP)    : {extraidos}")
    print(f"  Copiados  (no eran ZIP) : {copiados}")
    print(f"  Saltados  (ya existían) : {saltados}")
    print(f"  Errores                 : {errores}")
    print(f"Salida: {OUTPUT_ROOT}")
    print("=" * 60)


if __name__ == "__main__":
    main()
