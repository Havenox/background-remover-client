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
DEFAULT_URL = "http://192.168.18.18:8765"
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"}


def _load_env() -> None:
    env_file = REPO_ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _base_url() -> str:
    return (os.environ.get("BGR_URL") or DEFAULT_URL).rstrip("/")


def _api_key() -> str:
    return (os.environ.get("BGR_API_KEY") or "").strip()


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

    return {
        "mode": mode,
        "prompts": prompts,
        "exclude_prompts": excludes,
        "points": points,
        "anchor_frame": args.anchor_frame,
        "feather_px": args.feather,
        "choke_px": args.choke,
        "decontaminate": not args.no_decontaminate,
    }


def _collect_videos(inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in inputs:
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
        raise RuntimeError("Nenhum vídeo encontrado nos caminhos informados.")
    return files


def _ext_for_profile(profile: str) -> str:
    return {
        "prores4444": ".mov",
        "prores4444-4k": ".mov",
        "mov-png": ".mov",
        "webm-alpha": ".webm",
        "png-seq": ".zip",
    }[profile]


def cmd_check(_args: argparse.Namespace) -> int:
    curl = _curl_bin()
    url = _base_url()
    health = _http_json("GET", f"{url}/health")
    print(json.dumps({
        "ok": health.get("status") == "ok",
        "url": url,
        "curl": curl,
        "gpu": health.get("gpu_name"),
        "vram_free_mb": health.get("vram_free_mb"),
        "vram_total_mb": health.get("vram_total_mb"),
        "sam3_ready": health.get("sam3_token_configured"),
        "queue_depth": health.get("queue_depth"),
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
        else (REPO_ROOT / ".cache_previews" / f"{video.stem}_mask_preview.png")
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

    out_dir = (
        Path(args.out_dir).expanduser().resolve()
        if args.out_dir
        else (videos[0].parent / "removido")
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    preview_dir = (
        Path(args.preview_dir).expanduser().resolve()
        if args.preview_dir
        else (REPO_ROOT / ".cache_previews")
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
                else f"{v.stem}{ext}"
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

        results.append({
            "job_id": jid,
            "status": "completed",
            "input_mb": round(item["input_bytes"] / 1e6, 2),
            "output_file": str(out_path),
            "output_mb": round(out_path.stat().st_size / 1e6, 2),
            "preview_png": str(preview_path),
            "server_elapsed_sec": item["elapsed_sec"],
        })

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


def _add_clip_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--mode", choices=["auto", "prompt", "points", "smart"], default="auto")
    p.add_argument("--prompt", help="Objetos em inglês separados por vírgula (ex: 'person, wooden table')")
    p.add_argument("--exclude", help="Objetos a excluir em inglês (ex: 'bananas, placemat')")
    p.add_argument("--points", help="Pontos normalizados 'x,y,+;x,y,-' (ex: '0.58,0.45,+;0.94,0.33,-')")
    p.add_argument("--anchor-frame", type=int, default=0)
    p.add_argument("--feather", type=float, default=0.0)
    p.add_argument("--choke", type=float, default=0.0)
    p.add_argument("--no-decontaminate", action="store_true")


def main() -> int:
    _load_env()
    parser = argparse.ArgumentParser(description="Cliente remoto para background-remover")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Testa conexão e status da GPU no servidor")
    p_check.set_defaults(func=cmd_check)

    p_prev = sub.add_parser("preview", help="Gera prévia rápida da máscara (frame 0) sem renderizar o vídeo")
    p_prev.add_argument("video", help="Caminho do vídeo")
    p_prev.add_argument("--out", help="Caminho opcional do PNG de saída")
    _add_clip_flags(p_prev)
    p_prev.set_defaults(func=cmd_preview)

    p_run = sub.add_parser("run", help="Remove o fundo de 1 ou mais vídeos (ou pasta inteira)")
    p_run.add_argument("inputs", nargs="+", help="Arquivos de vídeo ou pasta")
    p_run.add_argument("--out-dir", help="Pasta de saída (padrão: <pasta_origem>/removido)")
    p_run.add_argument("--preview-dir", help="Pasta para salvar os PNGs de prévia")
    p_run.add_argument("--profile", choices=["prores4444", "prores4444-4k", "webm-alpha", "mov-png", "png-seq"], default="prores4444")
    p_run.add_argument("--concat", action="store_true", help="Concatenar vários vídeos em um único arquivo")
    p_run.add_argument("--output-name", help="Nome do arquivo final")
    p_run.add_argument("--keep-server-job", action="store_true", help="Não apagar o job do servidor após baixar")
    _add_clip_flags(p_run)
    p_run.set_defaults(func=cmd_run)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
