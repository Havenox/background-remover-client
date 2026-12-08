#!/usr/bin/env python3
"""Cliente leve (zero dependências externas) para o serviço background-remover na rede."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
ENV_FILE = REPO_ROOT / ".env"
CACHE_DIR = REPO_ROOT / ".cache_previews"
BATCH_MANIFEST = CACHE_DIR / "last_batch.json"
DEFAULT_URL = "http://192.168.18.18:8765"
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"}


def _read_env_dict() -> dict[str, str]:
    data: dict[str, str] = {}
    if not ENV_FILE.is_file():
        return data
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def _load_env() -> None:
    for k, v in _read_env_dict().items():
        if v:
            os.environ.setdefault(k, v)


def _write_env_dict(data: dict[str, str]) -> None:
    lines = [
        f"BGR_URL={data.get('BGR_URL') or DEFAULT_URL}",
        f"BGR_API_KEY={data.get('BGR_API_KEY', '')}",
        f"BGR_INPUT_DIR={data.get('BGR_INPUT_DIR', '')}",
        f"BGR_OUTPUT_DIR={data.get('BGR_OUTPUT_DIR', '')}",
    ]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _base_url() -> str:
    return (os.environ.get("BGR_URL") or DEFAULT_URL).rstrip("/")


def _api_key() -> str:
    return (os.environ.get("BGR_API_KEY") or "").strip()


def _configured_input_dir() -> Path | None:
    raw = (os.environ.get("BGR_INPUT_DIR") or "").strip()
    return Path(raw).expanduser().resolve() if raw else None


def _configured_output_dir() -> Path | None:
    raw = (os.environ.get("BGR_OUTPUT_DIR") or "").strip()
    return Path(raw).expanduser().resolve() if raw else None


def _curl_bin() -> str:
    candidates = ["curl.exe", "curl"] if platform.system() == "Windows" else ["curl"]
    for c in candidates:
        found = shutil.which(c)
        if found:
            return found
    raise RuntimeError("curl não encontrado no PATH.")


def _auth_curl_args() -> list[str]:
    key = _api_key()
    return ["-H", f"X-API-Key: {key}"] if key else []


def _http_json(method: str, url: str) -> dict:
    req = urllib.request.Request(url, method=method)
    key = _api_key()
    if key:
        req.add_header("X-API-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} em {url}: {body}") from exc


def _parse_points(spec: str | None) -> list[dict]:
    if not spec:
        return []
    out: list[dict] = []
    for item in spec.split(";"):
        part = item.strip()
        if not part:
            continue
        pieces = [p.strip() for p in part.split(",")]
        if len(pieces) != 3:
            raise ValueError(f"Ponto inválido '{part}'. Use 'x,y,+' ou 'x,y,-'.")
        x, y = float(pieces[0]), float(pieces[1])
        lbl_raw = pieces[2]
        if lbl_raw in ("+", "1"):
            label = 1
        elif lbl_raw in ("-", "0"):
            label = 0
        else:
            raise ValueError(f"Label inválido '{lbl_raw}'. Use '+' ou '-'.")
        out.append({"x": x, "y": y, "label": label})
    return out


def _parse_csv(spec: str | None) -> list[str]:
    if not spec:
        return []
    return [x.strip() for x in spec.split(",") if x.strip()]


def _build_clip_cfg(args: argparse.Namespace) -> dict:
    points = _parse_points(getattr(args, "points", None))
    prompts = _parse_csv(getattr(args, "prompt", None))
    excludes = _parse_csv(getattr(args, "exclude", None))

    mode = args.mode
    if mode == "auto":
        if points:
            mode = "points"
        elif prompts or excludes:
            mode = "prompt"

    cfg = {
        "mode": mode,
        "prompts": prompts,
        "exclude_prompts": excludes,
        "points": points,
        "anchor_frame": args.anchor_frame,
        "feather_px": args.feather,
        "choke_px": args.choke,
        "decontaminate": not args.no_decontaminate,
    }
    if getattr(args, "morph_close", None) is not None:
        cfg["morph_close_px"] = args.morph_close
    if getattr(args, "fill_holes", None) is not None:
        cfg["fill_holes_max_area"] = args.fill_holes
    return cfg


def _collect_videos(inputs: list[str]) -> list[Path]:
    targets = list(inputs)
    if not targets:
        in_dir = _configured_input_dir()
        if in_dir is None:
            raise RuntimeError(
                "Pasta de entrada não configurada. Rode 'python bgremove.py config --input-dir <pasta> --output-dir <pasta>'."
            )
        targets = [str(in_dir)]

    files: list[Path] = []
    for raw in targets:
        p = Path(raw).expanduser().resolve()
        if p.is_dir():
            found = sorted(
                f for f in p.iterdir()
                if f.is_file() and f.suffix.lower() in VIDEO_EXTS
            )
            files.extend(found)
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(f"Caminho não encontrado: {raw}")
    if not files:
        raise RuntimeError("Nenhum vídeo encontrado na pasta de entrada.")
    return files


def _ext_for_profile(profile: str) -> str:
    return {
        "prores4444": ".mov",
        "prores4444-4k": ".mov",
        "mov-png": ".mov",
        "webm-alpha": ".webm",
        "png-seq": ".zip",
    }[profile]


def _update_manifest(entries: list[dict]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict] = {}
    if BATCH_MANIFEST.is_file():
        try:
            for item in json.loads(BATCH_MANIFEST.read_text(encoding="utf-8")):
                existing[item["input_file"]] = item
        except Exception:
            existing = {}
    for entry in entries:
        existing[entry["input_file"]] = entry
    BATCH_MANIFEST.write_text(
        json.dumps(list(existing.values()), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def cmd_config(args: argparse.Namespace) -> int:
    data = _read_env_dict()
    if args.url is not None:
        data["BGR_URL"] = args.url.rstrip("/")
    elif not data.get("BGR_URL"):
        data["BGR_URL"] = DEFAULT_URL

    if args.api_key is not None:
        data["BGR_API_KEY"] = args.api_key

    if args.input_dir is not None:
        p_in = Path(args.input_dir).expanduser().resolve()
        if args.create_dirs:
            p_in.mkdir(parents=True, exist_ok=True)
        elif not p_in.is_dir():
            raise FileNotFoundError(f"Pasta de entrada não existe: {p_in}")
        data["BGR_INPUT_DIR"] = str(p_in)

    if args.output_dir is not None:
        p_out = Path(args.output_dir).expanduser().resolve()
        if args.create_dirs:
            p_out.mkdir(parents=True, exist_ok=True)
        elif not p_out.is_dir():
            raise FileNotFoundError(f"Pasta de saída não existe: {p_out}")
        data["BGR_OUTPUT_DIR"] = str(p_out)

    if any(v is not None for v in (args.url, args.api_key, args.input_dir, args.output_dir)):
        _write_env_dict(data)

    print(json.dumps({
        "env_file": str(ENV_FILE),
        "BGR_URL": data.get("BGR_URL") or DEFAULT_URL,
        "BGR_INPUT_DIR": data.get("BGR_INPUT_DIR", ""),
        "BGR_OUTPUT_DIR": data.get("BGR_OUTPUT_DIR", ""),
        "configured": bool(data.get("BGR_INPUT_DIR") and data.get("BGR_OUTPUT_DIR")),
    }, indent=2, ensure_ascii=False))
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    curl = _curl_bin()
    url = _base_url()
    health = _http_json("GET", f"{url}/health")
    in_dir = _configured_input_dir()
    out_dir = _configured_output_dir()
    print(json.dumps({
        "ok": health.get("status") == "ok",
        "url": url,
        "curl": curl,
        "gpu": health.get("gpu_name"),
        "vram_free_mb": health.get("vram_free_mb"),
        "vram_total_mb": health.get("vram_total_mb"),
        "sam3_ready": health.get("sam3_token_configured"),
        "queue_depth": health.get("queue_depth"),
        "input_dir": str(in_dir) if in_dir else "",
        "input_dir_exists": bool(in_dir and in_dir.is_dir()),
        "output_dir": str(out_dir) if out_dir else "",
        "output_dir_exists": bool(out_dir and out_dir.is_dir()),
        "folders_configured": bool(in_dir and out_dir),
    }, ensure_ascii=False))
    return 0 if health.get("status") == "ok" else 1


def cmd_preview(args: argparse.Namespace) -> int:
    curl = _curl_bin()
    url = _base_url()
    video = Path(args.video).expanduser().resolve()
    if not video.is_file():
        raise FileNotFoundError(f"Vídeo não encontrado: {video}")

    clip_cfg = _build_clip_cfg(args)
    out_path = (
        Path(args.out).expanduser().resolve()
        if args.out
        else (CACHE_DIR / f"{video.stem}_mask_preview.png")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    cmd = [
        curl, "-sS", "-f", "-D", "-", "-o", str(out_path),
        *_auth_curl_args(),
        "-X", "POST", f"{url}/v1/mask/preview",
        "-F", f"file=@{video}",
        "-F", f"config={json.dumps(clip_cfg)}",
    ]
    headers_raw = subprocess.check_output(cmd, text=True, errors="replace")
    elapsed = round(time.perf_counter() - t0, 2)

    meta = {}
    for line in headers_raw.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            if k.lower().startswith("x-"):
                meta[k.strip()] = v.strip()

    print(json.dumps({
        "preview_png": str(out_path),
        "elapsed_sec": elapsed,
        "mode": clip_cfg["mode"],
        "headers": meta,
    }, ensure_ascii=False))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    curl = _curl_bin()
    url = _base_url()
    videos = _collect_videos(args.inputs)
    clip_cfg = _build_clip_cfg(args)
    ext = _ext_for_profile(args.profile)

    if args.out_dir:
        out_dir = Path(args.out_dir).expanduser().resolve()
    else:
        cfg_out = _configured_output_dir()
        if cfg_out is None:
            raise RuntimeError(
                "Pasta de saída não configurada. Rode 'python bgremove.py config --input-dir <pasta> --output-dir <pasta>'."
            )
        out_dir = cfg_out
    out_dir.mkdir(parents=True, exist_ok=True)

    preview_dir = (
        Path(args.preview_dir).expanduser().resolve()
        if args.preview_dir
        else CACHE_DIR
    )
    preview_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    jobs: list[dict] = []

    if args.concat and len(videos) > 1:
        out_name = args.output_name or f"sem_fundo_lote{ext}"
        if not out_name.lower().endswith(ext):
            out_name = f"{Path(out_name).stem}{ext}"
        cfg = {
            "profile": args.profile,
            "concat": True,
            "output_name": out_name,
            "clips": [clip_cfg],
        }
        cmd = [curl, "-sS", "-f", *_auth_curl_args(), "-X", "POST", f"{url}/v1/jobs"]
        for v in videos:
            cmd.extend(["-F", f"files=@{v}"])
        cmd.extend(["-F", f"config={json.dumps(cfg)}"])
        resp = json.loads(subprocess.check_output(cmd, text=True))
        jobs.append({
            "job_id": resp["job_id"],
            "input_files": [str(v) for v in videos],
            "input_bytes": sum(v.stat().st_size for v in videos),
            "output_name": out_name,
            "stem": Path(out_name).stem,
        })
    else:
        for v in videos:
            out_name = (
                args.output_name
                if (args.output_name and len(videos) == 1)
                else f"{v.stem}_sem_fundo{ext}"
            )
            if not out_name.lower().endswith(ext):
                out_name = f"{Path(out_name).stem}{ext}"
            cfg = {
                "profile": args.profile,
                "concat": True,
                "output_name": out_name,
                "clips": [clip_cfg],
            }
            cmd = [
                curl, "-sS", "-f", *_auth_curl_args(),
                "-X", "POST", f"{url}/v1/jobs",
                "-F", f"files=@{v}",
                "-F", f"config={json.dumps(cfg)}",
            ]
            resp = json.loads(subprocess.check_output(cmd, text=True))
            jobs.append({
                "job_id": resp["job_id"],
                "input_files": [str(v)],
                "input_bytes": v.stat().st_size,
                "output_name": out_name,
                "stem": v.stem,
            })

    pending = {j["job_id"]: j for j in jobs}
    while pending:
        for jid in list(pending.keys()):
            st = _http_json("GET", f"{url}/v1/jobs/{jid}")
            if st["status"] in ("completed", "failed"):
                item = pending.pop(jid)
                item["status"] = st["status"]
                item["elapsed_sec"] = st.get("elapsed_sec")
                item["error"] = st.get("error")
        if pending:
            time.sleep(1.5)

    results = []
    manifest_entries = []
    failed = False
    for item in jobs:
        jid = item["job_id"]
        if item["status"] != "completed":
            failed = True
            results.append({
                "job_id": jid,
                "status": item["status"],
                "error": item["error"],
                "inputs": item["input_files"],
            })
            continue

        out_path = out_dir / item["output_name"]
        subprocess.check_call([
            curl, "-sS", "-f", "-o", str(out_path),
            *_auth_curl_args(), f"{url}/v1/jobs/{jid}/download",
        ])

        preview_path = preview_dir / f"{item['stem']}_preview.png"
        subprocess.check_call([
            curl, "-sS", "-f", "-o", str(preview_path),
            *_auth_curl_args(), f"{url}/v1/jobs/{jid}/preview",
        ])

        if not args.keep_server_job:
            try:
                _http_json("DELETE", f"{url}/v1/jobs/{jid}")
            except Exception:
                pass

        for in_file in item["input_files"]:
            manifest_entries.append({
                "input_file": in_file,
                "output_file": str(out_path),
            })

        results.append({
            "job_id": jid,
            "status": "completed",
            "input_mb": round(item["input_bytes"] / 1e6, 2),
            "output_file": str(out_path),
            "output_mb": round(out_path.stat().st_size / 1e6, 2),
            "preview_png": str(preview_path),
            "server_elapsed_sec": item["elapsed_sec"],
        })

    if manifest_entries:
        _update_manifest(manifest_entries)

    wall_sec = round(time.perf_counter() - t0, 2)
    total_in_mb = round(sum(j["input_bytes"] for j in jobs) / 1e6, 2)
    summary = {
        "ok": not failed,
        "out_dir": str(out_dir),
        "total_wall_sec": wall_sec,
        "input_total_mb": total_in_mb,
        "sec_per_mb": round(wall_sec / total_in_mb, 2) if total_in_mb > 0 else None,
        "items": results,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if failed else 0


def cmd_purge_input(_args: argparse.Namespace) -> int:
    if not BATCH_MANIFEST.is_file():
        print(json.dumps({"purged": [], "skipped": [], "reason": "Sem lote pendente para purga."}))
        return 0

    entries = json.loads(BATCH_MANIFEST.read_text(encoding="utf-8"))
    purged: list[str] = []
    skipped: list[dict] = []
    remaining: list[dict] = []

    for entry in entries:
        in_path = Path(entry["input_file"])
        out_path = Path(entry["output_file"])
        if not out_path.is_file() or out_path.stat().st_size <= 0:
            skipped.append({"input_file": str(in_path), "reason": "Saída ausente ou vazia"})
            remaining.append(entry)
            continue
        if in_path.is_file():
            in_path.unlink()
            purged.append(str(in_path))

    if remaining:
        BATCH_MANIFEST.write_text(json.dumps(remaining, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        BATCH_MANIFEST.unlink(missing_ok=True)

    print(json.dumps({"purged": purged, "skipped": skipped}, indent=2, ensure_ascii=False))
    return 0


def _add_clip_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--mode", choices=["auto", "prompt", "points", "smart"], default="auto")
    p.add_argument("--prompt", help="Objetos em inglês separados por vírgula (ex: 'person, wooden table')")
    p.add_argument("--exclude", help="Objetos a excluir em inglês (ex: 'bananas, placemat')")
    p.add_argument("--points", help="Pontos normalizados 'x,y,+;x,y,-' (ex: '0.58,0.45,+;0.94,0.33,-')")
    p.add_argument("--anchor-frame", type=int, default=0)
    p.add_argument("--feather", type=float, default=0.0)
    p.add_argument("--choke", type=float, default=0.0)
    p.add_argument("--morph-close", type=int, default=None, help="Fechamento morfológico em px (ex.: 0 desliga, omitido usa padrão 9 do servidor)")
    p.add_argument("--fill-holes", type=int, default=None, help="Área máxima (px) de furos internos preenchidos (ex.: 0 desliga, omitido usa padrão 3000)")
    p.add_argument("--no-decontaminate", action="store_true")


def main() -> int:
    _load_env()
    parser = argparse.ArgumentParser(description="Cliente remoto para background-remover")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cfg = sub.add_parser("config", help="Exibe ou grava pastas e URL do servidor no .env")
    p_cfg.add_argument("--show", action="store_true", help="Mostra a configuração atual")
    p_cfg.add_argument("--input-dir", help="Caminho completo da pasta de entrada")
    p_cfg.add_argument("--output-dir", help="Caminho completo da pasta de saída")
    p_cfg.add_argument("--url", help="URL do servidor background-remover")
    p_cfg.add_argument("--api-key", help="API key opcional")
    p_cfg.add_argument("--create-dirs", action="store_true", help="Cria as pastas caso ainda não existam")
    p_cfg.set_defaults(func=cmd_config)

    p_check = sub.add_parser("check", help="Testa conexão, GPU e pastas configuradas")
    p_check.set_defaults(func=cmd_check)

    p_prev = sub.add_parser("preview", help="Gera prévia rápida da máscara (frame 0) sem renderizar o vídeo")
    p_prev.add_argument("video", help="Caminho do vídeo")
    p_prev.add_argument("--out", help="Caminho opcional do PNG de saída")
    _add_clip_flags(p_prev)
    p_prev.set_defaults(func=cmd_preview)

    p_run = sub.add_parser("run", help="Remove o fundo dos vídeos (padrão: pasta de entrada configurada)")
    p_run.add_argument("inputs", nargs="*", help="Arquivos ou pasta (opcional; se omitido usa BGR_INPUT_DIR)")
    p_run.add_argument("--out-dir", help="Pasta de saída (opcional; se omitido usa BGR_OUTPUT_DIR)")
    p_run.add_argument("--preview-dir", help="Pasta para salvar os PNGs de prévia")
    p_run.add_argument("--profile", choices=["prores4444", "prores4444-4k", "webm-alpha", "mov-png", "png-seq"], default="prores4444")
    p_run.add_argument("--concat", action="store_true", help="Concatenar vários vídeos em um único arquivo")
    p_run.add_argument("--output-name", help="Nome do arquivo final")
    p_run.add_argument("--keep-server-job", action="store_true", help="Não apagar o job do servidor após baixar")
    _add_clip_flags(p_run)
    p_run.set_defaults(func=cmd_run)

    p_purge = sub.add_parser("purge-input", help="Apaga apenas os originais já entregues na saída")
    p_purge.set_defaults(func=cmd_purge_input)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
