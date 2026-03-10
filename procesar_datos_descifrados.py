import argparse
import base64
import binascii
import json
import shutil
from pathlib import Path

from Crypto.Cipher import AES
import lz4.frame


INPUT_ROOT = Path(r"C:\Users\SENA\Desktop\assets\datos_cambiados")
OUTPUT_ROOT = Path(r"C:\Users\SENA\Desktop\assets\datos_decifrados")

AES_KEYS = [
    ("DYTools", b"mdy8155zs2619lfm", b"s9mnbdk1giu2e3wn"),
    ("MapTools", b"ALf023F1fj3Feh23", b"LF318njkFGIY8959"),
]


def looks_like_base64(text: str) -> bool:
    compact = "".join(text.split())
    if len(compact) < 24 or len(compact) % 4 != 0:
        return False
    allowed = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
    return all(char in allowed for char in compact)


def is_probably_text(text: str) -> bool:
    if not text:
        return False
    bad = sum(1 for char in text if ord(char) < 9 or 13 < ord(char) < 32)
    return bad <= max(2, len(text) // 100)


def try_parse_json_text(text: str):
    stripped = text.strip()
    if not stripped:
        return None
    if stripped[0] not in "[{":
        return None
    try:
        return json.loads(stripped)
    except Exception:
        return None


def try_decrypt_base64_string(text: str):
    if not isinstance(text, str) or not looks_like_base64(text):
        return None

    compact = "".join(text.split())

    try:
        raw = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        return None

    if len(raw) == 0:
        return None

    best = None

    for key_name, key, iv in AES_KEYS:
        if len(raw) % 16 != 0:
            continue

        try:
            decrypted = AES.new(key, AES.MODE_CBC, iv).decrypt(raw).rstrip(b"\x00")
        except Exception:
            continue

        candidates = []
        try:
            candidates.append((f"{key_name}+lz4", lz4.frame.decompress(decrypted)))
        except Exception:
            pass
        candidates.append((f"{key_name}+raw", decrypted))

        for mode_name, candidate_bytes in candidates:
            for encoding in ("utf-8", "utf-8-sig"):
                try:
                    decoded = candidate_bytes.decode(encoding)
                except Exception:
                    continue

                if not is_probably_text(decoded):
                    continue

                parsed = try_parse_json_text(decoded)
                score = 100 if parsed is not None else 10
                score += min(len(decoded), 200) // 10

                candidate = {
                    "mode": mode_name,
                    "text": decoded,
                    "parsed": parsed,
                    "score": score,
                }

                if best is None or candidate["score"] > best["score"]:
                    best = candidate

    return best


def is_text_asset_wrapper(data) -> bool:
    if not isinstance(data, list) or len(data) < 6:
        return False
    meta = data[3]
    payload = data[5]
    if not isinstance(meta, list) or not meta:
        return False
    if not isinstance(payload, list) or not payload:
        return False
    first_meta = meta[0]
    first_payload = payload[0]
    if not isinstance(first_meta, list) or not isinstance(first_payload, list):
        return False
    return len(first_meta) > 0 and first_meta[0] == "cc.TextAsset" and len(first_payload) >= 3


def decode_text_asset_wrapper(data):
    encoded = data[5][0][2]
    result = try_decrypt_base64_string(encoded)
    if not result:
        return None, None
    if result["parsed"] is not None:
        return result["parsed"], result["mode"]
    return {"decoded_text": result["text"]}, result["mode"]


def decode_generic_value(value, stats):
    if isinstance(value, dict):
        return {key: decode_generic_value(subvalue, stats) for key, subvalue in value.items()}

    if isinstance(value, list):
        return [decode_generic_value(item, stats) for item in value]

    if isinstance(value, str):
        result = try_decrypt_base64_string(value)
        if result:
            stats["strings_decoded"] += 1
            return result["parsed"] if result["parsed"] is not None else result["text"]
        return value

    return value


def process_json_file(src: Path, dst: Path, stats):
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except Exception:
        shutil.copy2(src, dst)
        stats["copied"] += 1
        return

    output_data = data
    mode_used = None

    if is_text_asset_wrapper(data):
        decoded, mode_used = decode_text_asset_wrapper(data)
        if decoded is not None:
            output_data = decoded
            stats["text_assets_decoded"] += 1
        else:
            output_data = decode_generic_value(data, stats)
    else:
        output_data = decode_generic_value(data, stats)

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(output_data, ensure_ascii=False, indent=2), encoding="utf-8")
    stats["json_written"] += 1
    if mode_used:
        stats["modes"].add(mode_used)


def process_tree(input_root: Path, output_root: Path):
    stats = {
        "files_total": 0,
        "json_written": 0,
        "copied": 0,
        "text_assets_decoded": 0,
        "strings_decoded": 0,
        "modes": set(),
    }

    output_root.mkdir(parents=True, exist_ok=True)

    for src in input_root.rglob("*"):
        rel = src.relative_to(input_root)
        dst = output_root / rel

        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue

        stats["files_total"] += 1

        if src.suffix.lower() == ".json":
            process_json_file(src, dst, stats)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            stats["copied"] += 1

    return stats


def build_parser():
    parser = argparse.ArgumentParser(
        description="Clona datos_cambiados en datos_decifrados y descifra JSON/TextAsset usando AES/LZ4 detectado en el juego"
    )
    parser.add_argument("--input", default=str(INPUT_ROOT), help="Carpeta origen. Por defecto: datos_cambiados")
    parser.add_argument("--output", default=str(OUTPUT_ROOT), help="Carpeta destino. Por defecto: datos_decifrados")
    return parser


def main():
    args = build_parser().parse_args()
    input_root = Path(args.input).resolve()
    output_root = Path(args.output).resolve()

    if not input_root.exists() or not input_root.is_dir():
        raise SystemExit(f"La carpeta de entrada no existe: {input_root}")

    stats = process_tree(input_root, output_root)

    print("Proceso terminado.")
    print(f"Entrada              : {input_root}")
    print(f"Salida               : {output_root}")
    print(f"Archivos recorridos  : {stats['files_total']}")
    print(f"JSON escritos        : {stats['json_written']}")
    print(f"Archivos copiados    : {stats['copied']}")
    print(f"TextAsset descifrados: {stats['text_assets_decoded']}")
    print(f"Cadenas descifradas  : {stats['strings_decoded']}")
    print(f"Modos usados         : {', '.join(sorted(stats['modes'])) if stats['modes'] else 'ninguno'}")


if __name__ == "__main__":
    main()