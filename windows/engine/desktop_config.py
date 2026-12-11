#!/usr/bin/env python3
"""
desktop_config.py — Persistent local configuration for the Gemini Desktop DevKit GUI & bridge.

Stores user settings (active repository, security sandbox/readonly flags,
pluggable theme directory, tunnel mode, and auto-generated high-entropy secret path)
outside the git repository (default: %APPDATA%\\gemini-desktop-devkit\\config.json on Windows)
so open-source distributions never contain personal paths or credentials.
"""
from __future__ import annotations

import json
import os
import pathlib
import secrets
from typing import Any

SCHEMA_VERSION = 2
DEFAULT_THEME_DIR = "themes/celestia-daylight"
VALID_RETENTION_DAYS = {0, 1, 3, 7, 30, 90, 180}


def get_config_path() -> pathlib.Path:
    override = os.environ.get("DEVKIT_CONFIG_PATH", "").strip()
    if override:
        return pathlib.Path(override).expanduser().resolve()
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return pathlib.Path(appdata) / "gemini-desktop-devkit" / "config.json"
    return pathlib.Path.home() / ".gemini-desktop-devkit" / "config.json"


def get_default_log_dir() -> pathlib.Path:
    return get_config_path().parent / "logs"


def resolve_log_dir(cfg: dict[str, Any] | None = None) -> pathlib.Path:
    logging_cfg = (cfg or {}).get("logging") if isinstance(cfg, dict) else None
    raw = str((logging_cfg or {}).get("log_dir") or "").strip() if isinstance(logging_cfg, dict) else ""
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    return get_default_log_dir()


def default_config(repo_dir: str = "") -> dict[str, Any]:
    clean_repo = str(pathlib.Path(repo_dir).expanduser().resolve()) if repo_dir else ""
    recent = [clean_repo] if clean_repo else []
    return {
        "schema_version": SCHEMA_VERSION,
        "theme_dir": DEFAULT_THEME_DIR,
        "repo_dir": clean_repo,
        "recent_repos": recent,
        "tunnel_mode": "devtunnel",
        "tunnel_id": "",
        "listen_host": "127.0.0.1",
        "listen_port": 8765,
        "secret_path": secrets.token_urlsafe(24),
        "enabled_mcps": ["dev-turbo-mcp"],
        "custom_mcps": [],
        "security": {
            "sandbox_lock_to_repo": True,
            "readonly_mode": False,
            "require_bearer_token": False,
            "bearer_token": f"dk_live_{secrets.token_hex(12)}",
        },
        "logging": {
            "log_dir": "",
            "retention_days": 30,
        },
        "minimize_to_tray": True,
    }


def _deep_merge_defaults(loaded: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    merged = dict(defaults)
    for k, v in loaded.items():
        if k == "security" and isinstance(v, dict):
            sec = dict(defaults["security"])
            sec.update(v)
            merged["security"] = sec
        elif k == "logging" and isinstance(v, dict):
            log_cfg = dict(defaults["logging"])
            log_cfg.update(v)
            try:
                days = int(log_cfg.get("retention_days", 30))
            except Exception:
                days = 30
            log_cfg["retention_days"] = days if days in VALID_RETENTION_DAYS else 30
            log_cfg["log_dir"] = str(log_cfg.get("log_dir") or "").strip()
            merged["logging"] = log_cfg
        elif v is not None:
            merged[k] = v
    if not str(merged.get("secret_path") or "").strip():
        merged["secret_path"] = secrets.token_urlsafe(24)
    if not str(merged["security"].get("bearer_token") or "").strip():
        merged["security"]["bearer_token"] = f"dk_live_{secrets.token_hex(12)}"
    return merged


def load_or_create_config(repo_dir: str = "") -> tuple[dict[str, Any], pathlib.Path]:
    cfg_path = get_config_path()
    defaults = default_config(repo_dir=repo_dir)
    if cfg_path.is_file():
        try:
            raw = json.loads(cfg_path.read_text("utf-8"))
            if isinstance(raw, dict):
                cfg = _deep_merge_defaults(raw, defaults)
                if repo_dir and not cfg.get("repo_dir"):
                    cfg["repo_dir"] = str(pathlib.Path(repo_dir).expanduser().resolve())
                return cfg, cfg_path
        except Exception:
            pass
    save_config(defaults, cfg_path)
    return defaults, cfg_path


def save_config(cfg: dict[str, Any], cfg_path: pathlib.Path | None = None) -> pathlib.Path:
    target = cfg_path or get_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return target


def mask_secret(value: str) -> str:
    s = (value or "").strip()
    if len(s) <= 8:
        return "****" if s else ""
    return f"{s[:4]}***{s[-3:]}"


def sanitize_config(cfg: dict[str, Any], *, reveal_secrets: bool = False) -> dict[str, Any]:
    out = json.loads(json.dumps(cfg))
    if not reveal_secrets:
        out["secret_path"] = mask_secret(str(out.get("secret_path", "")))
        sec = out.get("security") or {}
        if isinstance(sec, dict) and sec.get("bearer_token"):
            sec["bearer_token"] = mask_secret(str(sec["bearer_token"]))
    return out


def apply_config_to_env(cfg: dict[str, Any]) -> None:
    repo = str(cfg.get("repo_dir") or "").strip()
    if repo:
        os.environ["DEVKIT_REPO_DIR"] = str(pathlib.Path(repo).expanduser().resolve())
    sec = cfg.get("security") or {}
    os.environ["DEVKIT_SANDBOX_LOCK"] = "1" if sec.get("sandbox_lock_to_repo", True) else "0"
    os.environ["DEVKIT_READONLY_MODE"] = "1" if sec.get("readonly_mode", False) else "0"
    os.environ["DEVKIT_HTTP_SECRET"] = str(cfg.get("secret_path") or "").strip("/")
    if sec.get("require_bearer_token") and sec.get("bearer_token"):
        os.environ["DEVKIT_HTTP_BEARER_TOKEN"] = str(sec["bearer_token"]).strip()
    else:
        os.environ.pop("DEVKIT_HTTP_BEARER_TOKEN", None)
    log_cfg = cfg.get("logging") if isinstance(cfg.get("logging"), dict) else {}
    os.environ["DEVKIT_LOG_DIR"] = str(resolve_log_dir(cfg))
    try:
        retention = int(log_cfg.get("retention_days", 30))
    except Exception:
        retention = 30
    os.environ["DEVKIT_LOG_RETENTION_DAYS"] = str(retention if retention in VALID_RETENTION_DAYS else 30)
