"""Depose le terminal sur ton depot GitHub puis cree le service Render.

Prerequis (secrets du projet, jamais dans le chat) :
  GITHUB_TOKEN    jeton qui peut ecrire dans le depot
  RENDER_API_KEY  cle API Render

Usage : backend/.venv/bin/python deploy_render.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVICE_NAME = "terminal-recherche"
REPO_NAME = "terminal-recherche"
BRANCH = "main"
REGION = "frankfurt"


def call(url: str, token: str, method: str = "GET", body: dict | None = None) -> object:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/json")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read().decode()
    return json.loads(raw) if raw else None


def unwrap(data: object) -> dict:
    """Render enveloppe parfois la reponse : {"service": {...}}."""
    if isinstance(data, dict) and isinstance(data.get("service"), dict):
        return data["service"]
    return data if isinstance(data, dict) else {}


def sec_email() -> str:
    path = ROOT / ".env"
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("SEC_CONTACT_EMAIL="):
            return line.split("=", 1)[1].strip()
    return ""


def push_to_github(token: str) -> str:
    """Envoie le code sur GitHub. Renvoie l'adresse https du depot."""
    try:
        user = call("https://api.github.com/user", token)
    except urllib.error.HTTPError as exc:
        print(f"Jeton GitHub refuse ({exc.code}).")
        raise SystemExit(1)
    login = user["login"]
    repo_url = f"https://github.com/{login}/{REPO_NAME}"
    try:
        call(f"https://api.github.com/repos/{login}/{REPO_NAME}", token)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print(f"Le depot {repo_url} n'existe pas. Cree-le (public, sans README) puis relance.")
            raise SystemExit(1)
        raise

    def git(*args: str) -> None:
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        if result.returncode != 0:
            print(result.stderr.strip())
            raise SystemExit(f"git {args[0]} a echoue.")

    git("config", "user.name", "Terminal")
    git("config", "user.email", "terminal@users.noreply.github.com")
    git("add", "-A")
    git("commit", "-m", "Terminal de recherche : app mobile installable")
    remote = f"https://x-access-token:{token}@github.com/{login}/{REPO_NAME}.git"
    git("push", remote, f"HEAD:{BRANCH}", "--force")
    print(f"Code envoye : {repo_url}")
    return repo_url


def find_service(token: str, owner: str) -> dict | None:
    services = call(f"https://api.render.com/v1/services?limit=100&name={SERVICE_NAME}", token)
    for entry in services or []:
        service = unwrap(entry)
        if service.get("name") == SERVICE_NAME:
            return service
    return None


def create_service(token: str, owner: str, repo_url: str, email: str) -> dict:
    body = {
        "type": "web_service",
        "name": SERVICE_NAME,
        "ownerId": owner,
        "repo": repo_url,
        "branch": BRANCH,
        "autoDeploy": "yes",
        "serviceDetails": {
            "env": "docker",
            "plan": "free",
            "region": REGION,
            "healthCheckPath": "/api/health",
            "envSpecificDetails": {"dockerfilePath": "./Dockerfile"},
            "envVars": [
                {"key": "SEC_CONTACT_EMAIL", "value": email},
                {"key": "DATA_DIR", "value": "/tmp/data"},
            ],
        },
    }
    try:
        return unwrap(call("https://api.render.com/v1/services", token, "POST", body))
    except urllib.error.HTTPError as exc:
        print("Render a refuse la creation :", exc.read().decode()[:500])
        raise SystemExit(1)


def wait_live(token: str, service_id: str) -> str:
    url = ""
    for _ in range(90):
        service = unwrap(call(f"https://api.render.com/v1/services/{service_id}", token))
        details = service.get("serviceDetails") or {}
        url = details.get("url") or url
        deploys = call(f"https://api.render.com/v1/services/{service_id}/deploys?limit=1", token)
        status = ""
        if deploys:
            first = deploys[0]
            # Chaque element est enveloppe : {"deploy": {...}}.
            status = (first.get("deploy") or first).get("status", "")
        print(f"  etat : {status or 'en attente'} {url}")
        if status == "live":
            return url
        if status in {"build_failed", "update_failed", "canceled", "pre_deploy_failed"}:
            raise SystemExit(f"Le deploiement a echoue ({status}). Regarde les journaux sur Render.")
        time.sleep(10)
    raise SystemExit("Trop long. Regarde l'avancement sur Render.")


def main() -> int:
    github = os.environ.get("GITHUB_TOKEN", "").strip()
    render = os.environ.get("RENDER_API_KEY", "").strip()
    if not github or not render:
        print("Il manque GITHUB_TOKEN ou RENDER_API_KEY dans les secrets du projet.")
        return 1

    repo_url = push_to_github(github)
    email = sec_email()
    if not email:
        print("Attention : pas d'email SEC dans .env.")

    owners = call("https://api.render.com/v1/owners?limit=1", render)
    owner = (owners[0].get("owner") or owners[0])["id"]

    service = find_service(render, owner)
    if service is None:
        service = create_service(render, owner, repo_url, email)
        print("Service Render cree.")
    else:
        print("Le service existe deja : on redeploie.")
        call(f"https://api.render.com/v1/services/{service['id']}/deploys", render, "POST", {})

    url = wait_live(render, service["id"])
    print(f"\nApplication en ligne : {url}")
    print(f"Tableau de bord : https://dashboard.render.com/web/{service['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
