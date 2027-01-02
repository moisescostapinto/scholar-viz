"""Verificador e atualizador automático do Scholar Viz via GitHub.

Detecta tanto:
1. Novas versões publicadas em GitHub Releases (tag semântica > __version__)
2. Novos commits enviados diretamente para a branch main no repositório
   (garantindo notificação a cada atualização publicada no repositório)

Opera de forma silenciosa em segundo plano (sem bloquear a abertura do app
e sem incomodar o usuário quando offline). Atualizações via git ou download
exigem sempre confirmação explícita do usuário.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

REPO_OWNER = "moisescostapinto"
REPO_NAME = "scholar-viz"
REPO_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}"
API_BASE = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}"


def _state_path() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "scholar-viz", "update_state.json")


def _load_state() -> dict:
    path = _state_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    path = _state_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def parse_version(text: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:4]) if nums else (0,)


def is_newer_version(remote: str, local: str) -> bool:
    rv = parse_version(remote)
    lv = parse_version(local)
    max_len = max(len(rv), len(lv))
    rv = rv + (0,) * (max_len - len(rv))
    lv = lv + (0,) * (max_len - len(lv))
    return rv > lv


def get_local_git_info(repo_dir: str | None = None) -> dict:
    if not repo_dir:
        repo_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isdir(os.path.join(repo_dir, ".git")):
        return {"is_git_repo": False, "repo_dir": repo_dir, "sha": "", "branch": "", "dirty": False}
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo_dir, stderr=subprocess.DEVNULL, text=True
        ).strip()
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir, stderr=subprocess.DEVNULL, text=True
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=repo_dir, stderr=subprocess.DEVNULL, text=True
        ).strip()
        return {
            "is_git_repo": True,
            "repo_dir": repo_dir,
            "sha": sha,
            "short_sha": sha[:7],
            "branch": branch,
            "dirty": bool(status),
        }
    except Exception:
        return {"is_git_repo": False, "repo_dir": repo_dir, "sha": "", "branch": "", "dirty": False}


def _gh_get_json(url: str, timeout: int = 6, etag: str = ""):
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", f"ScholarViz-Updater ({REPO_URL})")
    if etag:
        req.add_header("If-None-Match", etag)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return data, resp.headers.get("ETag", ""), 200
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return None, etag, 304
        if exc.code == 404:
            return None, "", 404
        raise


def _pick_asset_url(assets: list) -> str:
    if not assets:
        return ""
    plat = sys.platform
    preferred = []
    if plat == "win32":
        preferred = [".exe", "windows", "win"]
    elif plat == "darwin":
        preferred = [".dmg", "macos", "mac", "darwin"]
    else:
        preferred = [".deb", "linux", "appimage"]
    for kw in preferred:
        for a in assets:
            name = (a.get("name") or "").lower()
            if kw in name and a.get("browser_download_url"):
                return a["browser_download_url"]
    return assets[0].get("browser_download_url", "")


def check_for_updates(current_version: str, repo_dir: str | None = None,
                      timeout: int = 6, manual: bool = False) -> dict:
    """Consulta Releases e o commit mais recente em main no GitHub."""
    git_info = get_local_git_info(repo_dir)
    state = _load_state()
    result = {
        "has_update": False,
        "update_kind": "",        # "release" | "commit" | ""
        "current_version": current_version,
        "latest_version": current_version,
        "local_sha": git_info.get("sha", ""),
        "remote_sha": "",
        "remote_message": "",
        "remote_date": "",
        "release_notes": "",
        "release_url": REPO_URL,
        "download_url": "",
        "is_git_repo": git_info.get("is_git_repo", False),
        "is_dirty": git_info.get("dirty", False),
        "repo_dir": git_info.get("repo_dir", ""),
        "branch": git_info.get("branch", ""),
        "error": "",
    }

    try:
        # 1. Verifica GitHub Releases (se houver release publicada)
        rel_data, _rel_etag, rel_code = _gh_get_json(f"{API_BASE}/releases/latest", timeout=timeout)
        if rel_code == 200 and isinstance(rel_data, dict):
            tag = (rel_data.get("tag_name") or "").strip()
            clean_tag = tag.lstrip("vV")
            if clean_tag and is_newer_version(clean_tag, current_version):
                result.update({
                    "has_update": True,
                    "update_kind": "release",
                    "latest_version": clean_tag,
                    "release_notes": (rel_data.get("body") or "").strip(),
                    "release_url": rel_data.get("html_url") or f"{REPO_URL}/releases/latest",
                    "download_url": _pick_asset_url(rel_data.get("assets") or []),
                })

        # 2. Verifica último commit na branch main (pega qualquer push novo!)
        commit_etag = "" if manual else state.get("commit_etag", "")
        c_data, new_etag, c_code = _gh_get_json(
            f"{API_BASE}/commits/main", timeout=timeout, etag=commit_etag
        )
        if c_code == 304:
            # Nada mudou desde a última consulta
            remote_sha = state.get("last_remote_sha", "")
            remote_msg = state.get("last_remote_msg", "")
            remote_date = state.get("last_remote_date", "")
        elif c_code == 200 and isinstance(c_data, dict):
            remote_sha = (c_data.get("sha") or "").strip()
            commit_obj = c_data.get("commit") or {}
            remote_msg = (commit_obj.get("message") or "").splitlines()[0].strip()
            remote_date = ((commit_obj.get("author") or {}).get("date") or "")[:10]
            state["commit_etag"] = new_etag
            state["last_remote_sha"] = remote_sha
            state["last_remote_msg"] = remote_msg
            state["last_remote_date"] = remote_date
            _save_state(state)
        else:
            remote_sha = remote_msg = remote_date = ""

        result["remote_sha"] = remote_sha
        result["remote_message"] = remote_msg
        result["remote_date"] = remote_date

        # Se ainda não há release mais nova, compara commit de main com o local
        if not result["has_update"] and remote_sha:
            if git_info.get("is_git_repo"):
                local_sha = git_info.get("sha", "")
                if local_sha and remote_sha != local_sha:
                    # Verifica se o remote_sha já é ancestral do local (ex.: branch à frente de main)
                    is_ancestor = False
                    try:
                        rc = subprocess.call(
                            ["git", "merge-base", "--is-ancestor", remote_sha, local_sha],
                            cwd=git_info["repo_dir"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        is_ancestor = (rc == 0)
                    except Exception:
                        is_ancestor = False
                    if not is_ancestor:
                        result["has_update"] = True
                        result["update_kind"] = "commit"
                        result["release_url"] = f"{REPO_URL}/commit/{remote_sha}"
            else:
                seen_sha = state.get("installed_sha", "")
                if not seen_sha:
                    state["installed_sha"] = remote_sha
                    _save_state(state)
                elif remote_sha != seen_sha:
                    result["has_update"] = True
                    result["update_kind"] = "commit"
                    result["release_url"] = f"{REPO_URL}/commit/{remote_sha}"

    except Exception as exc:
        result["error"] = str(exc)

    return result


def perform_git_update(repo_dir: str) -> tuple[bool, str]:
    """Atualiza um clone git limpo usando git pull --ff-only origin main."""
    info = get_local_git_info(repo_dir)
    if not info["is_git_repo"]:
        return False, "Esta instalação não é um repositório Git local. Baixe a nova versão pelo GitHub."
    if info["dirty"]:
        return False, (
            "Há alterações locais não salvas neste repositório Git. "
            "Para proteger seu trabalho, faça commit ou stash antes de atualizar."
        )
    try:
        proc = subprocess.run(
            ["git", "pull", "--ff-only", "origin", "main"],
            cwd=repo_dir, capture_output=True, text=True, timeout=60,
        )
        if proc.returncode == 0:
            msg = (proc.stdout or "").strip() or "Atualizado com sucesso."
            return True, msg
        err = (proc.stderr or proc.stdout or "").strip()
        return False, f"Não foi possível aplicar a atualização automática:\n{err}"
    except Exception as exc:
        return False, f"Erro ao executar git pull: {exc}"


def download_release_asset(url: str, dest_path: str, timeout: int = 60) -> str:
    """Baixa o instalador/executável da release para o caminho escolhido."""
    req = urllib.request.Request(url, method="GET")
    req.add_header("User-Agent", f"ScholarViz-Updater ({REPO_URL})")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    with open(dest_path, "wb") as f:
        f.write(data)
    return dest_path
