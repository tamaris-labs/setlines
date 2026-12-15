#!/usr/bin/env python3
"""Agent Setlines : relie une machine à la Console Setlines (rc.22, lot CB, issue #177).

Un fichier, Python 3 (bibliothèque standard seule), lancé par systemd sur l'hôte, hors de tout
conteneur. Il vient à la console en HTTPS sortant ; la console ne se connecte jamais à la machine.

    setline-agent enroler <code> --console https://… [--nom NOM] [--kit DOSSIER] [--proxy URL]
    setline-agent service            boucle de systemd (setline-agent.service)
    setline-agent une-fois           un seul échange avec la console, puis s'arrête
    setline-agent statut             configuration (sans la clé), dernier contact, relevés gardés
    setline-agent actions            liste fermée des actions, scripts et empreintes
    setline-agent relever            relevé de la machine, affiché
    setline-agent controle | sauvegarde [pile] | antivirus marche|arret | redemarrer <pile>
                  | remise-demo | mise-a-jour <version> | mettre-a-jour-agent <n>
                                     la même action qu'en console, lancée à la main
    setline-agent mettre-a-jour-kit setline-kit-X.zip [--kit dossier]
                                     instance du kit : vérifie la signature, sauvegarde, met à
                                     jour sur place, contrôle, revient en arrière en cas d'échec ;
                                     l'instance : --kit, sinon celle de l'agent ou de la
                                     configuration, sinon le dossier courant
    setline-agent version            version de l'agent (un entier)
    setline-agent verifier-essai     après une mise à jour de l'agent : revient à la version
                                     précédente si la nouvelle n'a pas joint la console à temps
    setline-agent smtp               instance du kit : saisit le mot de passe SMTP sur la machine
                                     (il ne passe jamais par la console), puis la démarre

Trois dispositions (lot CG) : « ovh » (le VPS de deploy/ovh, piles demo, essai, frontal,
console), « kit » (une instance installée par le kit, pile « client » : sauvegarde et
redémarrage, seulement si son administrateur a accordé la portée operer), « aucune » (machine
vide : la console peut y installer une instance, dans /srv/setline-kit).

Principes (étude docs/etudes/console-plateforme.md, § 2.3 et 4.3) :

- **Liste fermée** : l'agent n'exécute que les actions de ACTIONS, chacune liée à un script livré
  avec la version et à son empreinte SHA-256 ; paramètres validés ; jamais de commande libre ni
  d'interpréteur de commandes. Une action inconnue est refusée et rapportée.
- **Une action à la fois** sur une machine (verrou), qu'elle vienne de la console ou de la main.
- **Console en panne : rien ne change.** Les relevés sont gardés localement (24 h), les minuteurs
  de la machine continuent, et chaque action se lance à la main.
- **Requêtes signées** : HMAC-SHA256 de la méthode, du chemin, de l'heure (ms, strictement
  croissante) et de l'empreinte du corps, avec la clé reçue à l'enrôlement.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import hmac
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

#: Version de l'agent (#243) : un entier, augmenté à chaque changement de ce fichier. La CI le
#: vérifie contre deploy/agent/VERSION.sha256 (scripts/version-agent.sh l'augmente) ; la console
#: compare la version remontée à celle de l'agent qu'elle sert (« agent en retard »).
VERSION = "14"

CONFIG = Path(os.environ.get("SETLINE_AGENT_CONFIG", "/etc/setline-agent/agent.json"))
STATE = Path(os.environ.get("SETLINE_AGENT_STATE", "/var/lib/setline-agent"))
ROOT = Path(os.environ.get("SETLINE_ROOT", "/srv/setline"))
#: Dossier deploy/ livré avec la version : celui qui contient l'agent
DEPLOY = Path(os.environ.get("SETLINE_AGENT_DEPLOY", Path(__file__).resolve().parent.parent))

#: Rythme des relevés : 2 min, 30 s quand une action attend (la console le dit)
INTERVAL = 120
BUFFER_SECONDS = 24 * 3600
OUTPUT_TAIL = 4000

PILES = ("demo", "essai", "frontal", "console")
BACKUP_PILES = ("demo", "essai", "console")
#: Instances qu'on restaure depuis la console (0.1.1) : la console elle-même se restaure sur site
RESTORE_PILES = ("demo", "essai")
#: Nom d'une archive de backup.sh ; rien d'autre n'est accepté pour une restauration
ARCHIVE_RE = re.compile(r"^setline-\d{8}-\d{6}\.tar(\.enc)?$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(-rc\.\d+(\.\d+)?)?$")
#: Où la console installe une instance sur une machine vide (lot CG)
KIT_TARGET = Path(os.environ.get("SETLINE_KIT_TARGET", "/srv/setline-kit"))
#: Clé publique Ed25519 de l'éditeur (#187) : les fichiers du kit remis par la console ne sont
#: écrits que si leur manifeste porte sa signature. Posée par scripts/cle-signature-kit.sh ; vide,
#: l'installation d'une instance depuis la console est refusée (« kit non signé »).
KIT_PUBLIC_KEY = """
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAf/Oe1Y/AmVtAvIovgvDU4KGnXjGVbEKQdkarpjB2Wlk=
-----END PUBLIC KEY-----
"""
#: Nom de la pile d'une instance du kit, côté console
KIT_PILE = "client"


class Refused(Exception):
    """Action refusée avant toute exécution (inconnue, paramètres, empreinte, verrou)."""


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(message: str) -> None:
    print(f"setline-agent : {message}", file=sys.stderr, flush=True)


# --- Liste fermée des actions ---


def _ovh(name: str) -> Path:
    return DEPLOY / "ovh" / name


def _pile(params: dict, allowed: tuple, default: str | None = None) -> str:
    pile = params.get("pile", default)
    if pile not in allowed:
        raise Refused(f"pile inconnue : {pile!r} (attendu : {', '.join(allowed)})")
    return pile


def _no_params(params: dict) -> None:
    if params:
        raise Refused("cette action ne prend aucun paramètre")


def _read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def plan_controle(params):
    _no_params(params)
    return [["bash", str(_ovh("exploitation.sh")), "controle"]]


def result_controle(params, ok):
    control = _read_json(ROOT / "essai" / "exploitation" / "controle.json") or {}
    verification = _read_json(ROOT / "essai" / "exploitation" / "verification.json") or {}
    code = control.get("verification_code")
    return (
        ok and code == 0,
        {"controle": control, "verification": verification.get("lines")},
        "Contrôle sans défaut" if ok and code == 0 else "Contrôle : défaut relevé",
    )


def plan_sauvegarde(params):
    pile = _pile(params, BACKUP_PILES, "essai")
    return [
        [
            "bash",
            str(_ovh("setline.sh")),
            pile,
            "exec",
            "-T",
            "backup",
            "sh",
            "/deploy/backup.sh",
        ]
    ]


def plan_antivirus(params):
    state = params.get("etat")
    if state not in ("marche", "arret") or set(params) - {"etat"}:
        raise Refused("antivirus : paramètre « etat » attendu, marche ou arret")
    return [["bash", str(_ovh("antivirus.sh")), "appliquer"]]


def prepare_antivirus(params):
    folder = ROOT / "essai" / "antivirus"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / ".demande.json.tmp"
    tmp.write_text(json.dumps({"action": params["etat"], "by": "agent"}))
    tmp.replace(folder / "demande.json")


def result_antivirus(params, ok):
    state = _read_json(ROOT / "essai" / "antivirus" / "etat.json")
    return ok, {"antivirus": state}, f"Antivirus : {params['etat']} demandé"


def plan_redemarrer(params):
    pile = _pile(params, PILES)
    if set(params) - {"pile"}:
        raise Refused("redemarrer : seul le paramètre « pile » est permis")
    return [["bash", str(_ovh("setline.sh")), pile, "restart"]]


def plan_remise_demo(params):
    _no_params(params)
    return [["bash", str(_ovh("remise-a-zero-demo.sh"))]]


def plan_mise_a_jour(params):
    version = str(params.get("version", ""))
    if not VERSION_RE.fullmatch(version) or set(params) - {"version"}:
        raise Refused("mise-a-jour : version attendue de la forme 0.1.0 ou 0.1.0-rc.22")
    return [["bash", str(_ovh("mettre-a-jour.sh")), version]]


def backup_dir(pile: str) -> Path:
    """Dossier des sauvegardes d'une pile du VPS : SETLINE_BACKUP_PATH de son .env."""
    configured = env_value(ROOT / pile / ".env", "SETLINE_BACKUP_PATH")
    return Path(configured) if configured else ROOT / pile / "sauvegardes"


def _archive(params: dict, folder: Path) -> str:
    archive = str(params.get("archive", ""))
    if not ARCHIVE_RE.fullmatch(archive):
        raise Refused("restauration : nom d'archive attendu setline-AAAAMMJJ-HHMMSS.tar[.enc]")
    if not (folder / archive).is_file():
        raise Refused(f"restauration : archive absente des sauvegardes de l'instance ({archive})")
    return archive


#: Scripts renommés en anglais en 1.1.4 (option B) : nouveau nom → ancien. L'ancien nom reste un
#: relais dans le kit deux versions au moins ; l'agent le lance encore sur une instance ou un kit
#: d'avant la 1.1.4 (agent mis à jour avant le kit, retour à la version précédente).
RESTORE_INSTANCE = "restore-instance.sh"
RENAMED = {RESTORE_INSTANCE: "restaurer.sh"}


def renamed(path: Path, version_folder: Path | None = None) -> Path:
    """Le script sous son nouveau nom, ou sous l'ancien si la version (son dossier, ou celui
    d'une version gardée) ne connaît que lui : kit d'avant la 1.1.4."""
    old = RENAMED.get(path.name)
    folder = version_folder or path.parent
    if old and not (folder / path.name).exists() and (folder / old).exists():
        return path.parent / old
    return path


def plan_restauration(params):
    """Restauration sur la même machine (0.1.1) : la phrase reste dans le .env de l'instance."""
    pile = _pile(params, RESTORE_PILES)
    if set(params) - {"pile", "archive"}:
        raise Refused("restauration : seuls « pile » et « archive » sont permis")
    archive = _archive(params, backup_dir(pile))
    return [["sh", str(renamed(DEPLOY / RESTORE_INSTANCE)), "ovh", pile, archive]]


def result_restauration(params, ok):
    message = (
        f"Restauration de {params.get('archive')} faite (sauvegarde de sécurité prise avant)"
        if ok
        else None
    )
    return ok, {}, message


def archives_of(folder: Path, limit: int = 40) -> list[dict]:
    """Les archives d'une instance, les plus récentes d'abord : nom, taille, chiffrée. Jamais
    leur contenu."""
    try:
        files = [f for f in folder.iterdir() if ARCHIVE_RE.fullmatch(f.name) and f.is_file()]
    except OSError:
        return []
    files.sort(key=lambda f: f.name, reverse=True)
    out = []
    for f in files[:limit]:
        try:
            size = f.stat().st_size
        except OSError:
            continue
        out.append({"name": f.name, "bytes": size, "encrypted": f.name.endswith(".enc")})
    return out


def archives() -> dict:
    """Archives restaurables depuis la console, par pile."""
    if layout() == "ovh":
        return {
            p: archives_of(backup_dir(p)) for p in RESTORE_PILES if (ROOT / p / ".env").is_file()
        }
    if layout() == "kit":
        folder = kit_dir()
        if folder is not None:
            return {KIT_PILE: archives_of(kit_backup_dir(folder))}
    return {}


# --- Mise à jour de l'agent depuis la console (#243) ---
#
# La console sert l'agent de sa version ; son empreinte figure au manifeste signé par l'éditeur
# (le même que celui du kit). L'agent vérifie la signature avec la clé qu'il embarque, puis
# l'empreinte, puis que la nouvelle version démarre (« version »), avant d'écrire quoi que ce soit.
# Il garde l'ancienne à côté (setline-agent.py.precedent), se remplace et s'arrête : systemd le
# relance (Restart=always). Un marqueur « en essai » suit la nouvelle version : si elle ne joint
# pas la console dans les 10 min, ou redémarre plus de trois fois sans y parvenir, l'agent revient
# à la précédente et le dit au relevé suivant. Une vérification programmée (systemd-run), lancée
# avec l'ancienne version, fait de même si la nouvelle ne démarre pas du tout.

AGENT_UPDATE = "mettre-a-jour-agent"
AGENT_FILE = "agent/setline-agent.py"
AGENT_VERSION_RE = re.compile(r'^VERSION = "(\d{1,6})"$', re.M)
#: Délai pour joindre la console après une mise à jour, sinon retour à la version précédente
TRIAL_SECONDS = 600
#: Démarrages de la nouvelle version sans contact avec la console, au-delà : retour arrière
TRIAL_STARTS = 3
#: Vrai quand l'agent vient de se remplacer : le service s'arrête, systemd le relance
RESTART = False


def agent_path() -> Path:
    return Path(__file__).resolve()


def previous_path(path: Path) -> Path:
    return path.with_name(path.name + ".precedent")


def trial_marker() -> Path:
    return STATE / "agent-en-essai.json"


def read_trial() -> dict | None:
    trial = _read_json(trial_marker())
    return trial if isinstance(trial, dict) else None


def write_trial(trial: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = trial_marker().with_suffix(".tmp")
    tmp.write_text(json.dumps(trial))
    tmp.replace(trial_marker())


def plan_agent_update(params):
    version = str(params.get("version", ""))
    if not re.fullmatch(r"\d{1,6}", version) or set(params) - {"version"}:
        raise Refused("mettre-a-jour-agent : version attendue (un nombre)")
    if int(version) <= int(VERSION):
        raise Refused(f"agent déjà en version {VERSION} : rien à mettre à jour")
    return []


def prepare_agent_update(params):
    """Reçoit l'agent de la console, le vérifie (signature, empreinte, démarrage), puis se
    remplace en gardant la version courante à côté. Rien n'est écrit avant la fin des contrôles."""
    config = load_config()
    if config is None:
        raise Refused("agent non enrôlé")
    try:
        answer = call(config, "POST", "/api/agents/agent", {"version": params["version"]})
    except ConsoleError as exc:
        raise Refused(f"agent non reçu : {exc}") from exc
    content = answer.get("content")
    if not isinstance(content, str) or answer.get("version") != params["version"]:
        raise Refused("la console ne sert pas cette version de l'agent")
    signed = verify_manifest(
        answer.get("manifest"),
        answer.get("signature"),
        str(answer.get("release") or ""),
    )
    if signed.get(AGENT_FILE) != hashlib.sha256(content.encode()).hexdigest():
        raise Refused("empreinte de l'agent différente du manifeste signé")
    found = AGENT_VERSION_RE.search(content)
    if not found or found.group(1) != params["version"]:
        raise Refused("le fichier reçu ne porte pas la version annoncée")
    install_agent(content, params["version"])


def install_agent(content: str, version: str) -> None:
    global RESTART
    me = agent_path()
    new = me.with_name(f".{me.name}.nouveau")
    new.write_text(content)
    os.chmod(new, 0o755)
    try:
        done = subprocess.run(
            [sys.executable, str(new), "version"],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        problem = None if done.returncode == 0 and done.stdout.strip() == version else done.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        problem = str(exc)
    if problem is not None:
        new.unlink(missing_ok=True)
        last = (problem.strip().splitlines() or ["version inattendue"])[-1][:200]
        raise Refused(f"la nouvelle version ne démarre pas : {last}")
    shutil.copy2(me, previous_path(me))
    write_trial(
        {
            "from": VERSION,
            "to": version,
            "path": str(me),
            "since": time.time(),
            "starts": 0,
            "action_id": None,
        }
    )
    os.replace(new, me)
    RESTART = True
    schedule_trial_check(me)


def schedule_trial_check(path: Path) -> None:
    """Vérification programmée, lancée avec l'ancienne version : elle seule peut revenir en
    arrière si la nouvelle ne démarre pas du tout. Sans systemd, le marqueur suffit."""
    if os.environ.get("SETLINE_SANS_SYSTEMD") == "1" or not Path("/run/systemd/system").is_dir():
        return
    if shutil.which("systemd-run") is None:
        return
    command = [
        "systemd-run",
        f"--unit=setline-agent-essai-{int(time.time())}",
        f"--on-active={TRIAL_SECONDS + 60}",
        f"--setenv=SETLINE_AGENT_STATE={STATE}",
        f"--setenv=SETLINE_AGENT_CONFIG={CONFIG}",
        sys.executable,
        str(previous_path(path)),
        "verifier-essai",
    ]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
        if done.returncode != 0:
            log(f"vérification de l'essai non programmée : {done.stderr.strip()[:200]}")
    except (OSError, subprocess.TimeoutExpired) as exc:
        log(f"vérification de l'essai non programmée : {exc}")


def result_agent_update(params, ok):
    if not ok:
        return ok, {}, None
    return (
        True,
        {"precedent": VERSION},
        (
            f"Agent {params['version']} installé (version {VERSION} gardée à côté) : redémarrage,"
            " puis confirmation au premier relevé"
        ),
    )


def agent_report(trial: dict, ok: bool, message: str) -> dict:
    report = {
        "name": AGENT_UPDATE,
        "params": {"version": trial.get("to")},
        "state": "done" if ok else "failed",
        "ok": ok,
        "message": message,
        "result": {"from": trial.get("from"), "to": trial.get("to")},
        "agent_version": VERSION,
        "finished_at": now_iso(),
    }
    if trial.get("action_id"):
        report["id"] = trial["action_id"]
    else:
        report["local"] = True
    return report


def rollback(trial: dict, reason: str) -> bool:
    """Remet la version précédente à sa place ; le compte rendu part au relevé suivant."""
    path = Path(trial.get("path") or agent_path())
    previous = previous_path(path)
    trial_marker().unlink(missing_ok=True)
    if not previous.is_file():
        log(f"retour arrière impossible : {previous} absent")
        return False
    tmp = path.with_name(f".{path.name}.retour")
    shutil.copy2(previous, tmp)
    os.replace(tmp, path)
    report = agent_report(trial, False, f"Retour à la version {trial.get('from')} : {reason}")
    keep_results(pending_results() + [report])
    journal_local(report)
    log(f"retour à la version {trial.get('from')} de l'agent : {reason}")
    return True


def trial_start() -> bool:
    """Au démarrage du service. Rend False si la version en essai vient d'être abandonnée : le
    service s'arrête alors, et systemd le relance sur la version précédente."""
    trial = read_trial()
    if trial is None:
        return True
    if trial.get("to") != VERSION:
        # Remplacement inachevé, ou retour arrière déjà fait : le marqueur ne dit plus rien
        trial_marker().unlink(missing_ok=True)
        return True
    trial["starts"] = int(trial.get("starts") or 0) + 1
    write_trial(trial)
    if trial["starts"] > TRIAL_STARTS:
        return not rollback(trial, f"{TRIAL_STARTS} redémarrages sans joindre la console")
    return True


def trial_check() -> bool:
    """Entre deux relevés : la version en essai a-t-elle dépassé son délai sans contact ?"""
    trial = read_trial()
    if trial is None or trial.get("to") != VERSION:
        return True
    if time.time() - float(trial.get("since") or 0) <= TRIAL_SECONDS:
        return True
    minutes = TRIAL_SECONDS // 60
    return not rollback(trial, f"console injoignable {minutes} min après la mise à jour")


def trial_confirm(config: dict) -> None:
    """Premier relevé accepté par la console : la nouvelle version est adoptée."""
    trial = read_trial()
    if trial is None or trial.get("to") != VERSION:
        return
    trial_marker().unlink(missing_ok=True)
    report = agent_report(trial, True, f"Agent en version {VERSION} (avant : {trial.get('from')})")
    journal_local(report)
    if report.get("id"):
        try:
            call(config, "POST", f"/api/agents/actions/{report['id']}", report)
            return
        except ConsoleError:
            pass
    keep_results(pending_results() + [report])


def note_trial_action(action_id: str | None) -> None:
    """L'action de la console qui a lancé l'essai : son compte rendu final viendra après."""
    trial = read_trial()
    if trial is not None and action_id:
        trial["action_id"] = action_id
        write_trial(trial)


AGENT_ACTION = (
    ("self",),
    prepare_agent_update,
    plan_agent_update,
    result_agent_update,
    True,
    300,
)

#: nom → (scripts liés, préparation, plan, lecture du résultat, irréversible, délai en s)
ACTIONS = {
    "controle": (
        ("ovh/exploitation.sh", "ovh/verifier.sh"),
        None,
        plan_controle,
        result_controle,
        False,
        600,
    ),
    "sauvegarde": (
        ("ovh/setline.sh", "backup.sh"),
        None,
        plan_sauvegarde,
        None,
        False,
        3600,
    ),
    "antivirus": (
        ("ovh/antivirus.sh",),
        prepare_antivirus,
        plan_antivirus,
        result_antivirus,
        False,
        900,
    ),
    "redemarrer": (("ovh/setline.sh",), None, plan_redemarrer, None, False, 600),
    "remise-demo": (
        ("ovh/remise-a-zero-demo.sh",),
        None,
        plan_remise_demo,
        None,
        True,
        1800,
    ),
    "mise-a-jour": (
        ("ovh/mettre-a-jour.sh",),
        None,
        plan_mise_a_jour,
        None,
        True,
        3600,
    ),
    "restauration": (
        (RESTORE_INSTANCE, "restore.sh", "backup.sh", "ovh/setline.sh"),
        None,
        plan_restauration,
        result_restauration,
        True,
        3600,
    ),
    AGENT_UPDATE: AGENT_ACTION,
}


# --- Instance du kit (lot CG) : pile « client », actions lancées par docker compose ---


def is_kit(folder: Path) -> bool:
    """Un dossier du kit installé : compose, réglages, manifeste de livraison."""
    return all((folder / name).is_file() for name in ("docker-compose.yml", ".env", "MANIFESTE"))


def kit_dir() -> Path | None:
    """Le kit de cette machine : désigné (SETLINE_KIT_DIR, puis --kit à l'enrôlement ou
    installation par la console), sinon celui qui contient l'agent (kit/agent/setline-agent.py)."""
    candidates = [
        os.environ.get("SETLINE_KIT_DIR"),
        (load_config() or {}).get("kit"),
        str(DEPLOY),
    ]
    for candidate in candidates:
        if candidate and is_kit(Path(candidate)):
            return Path(candidate)
    return None


def _kit() -> Path:
    folder = kit_dir()
    if folder is None:
        raise Refused("aucune instance du kit sur cette machine")
    return folder


def compose(folder: Path, *args: str) -> list[str]:
    """docker compose sur le kit ; ses profils (https, antivirus) viennent de COMPOSE_PROFILES,
    dans son .env."""
    return ["docker", "compose", "--project-directory", str(folder), *args]


def _client_pile(params: dict) -> None:
    if params.get("pile", KIT_PILE) != KIT_PILE or set(params) - {"pile"}:
        raise Refused(f"instance du kit : seule la pile « {KIT_PILE} » est permise")


def plan_kit_sauvegarde(params):
    _client_pile(params)
    return [compose(_kit(), "exec", "-T", "backup", "sh", "/deploy/backup.sh")]


def plan_kit_redemarrer(params):
    _client_pile(params)
    return [compose(_kit(), "restart")]


def kit_backup_dir(folder: Path) -> Path:
    """Sauvegardes du kit : SETLINE_BACKUP_PATH de son .env, relatif au kit s'il l'est."""
    configured = env_value(folder / ".env", "SETLINE_BACKUP_PATH") or "./sauvegardes"
    path = Path(configured)
    return path if path.is_absolute() else folder / path


def plan_kit_restauration(params):
    if params.get("pile", KIT_PILE) != KIT_PILE or set(params) - {"pile", "archive"}:
        raise Refused(f"restauration : seule la pile « {KIT_PILE} » et « archive » sont permises")
    folder = _kit()
    archive = _archive(params, kit_backup_dir(folder))
    return [["sh", str(renamed(folder / RESTORE_INSTANCE)), "kit", str(folder), archive]]


#: Paramètres de l'installation d'une instance : domaine, administrateur, organisation, SMTP sans
#: mot de passe (il se saisit sur la machine : setline-agent smtp), certificat (S6)
HOST_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,63}$")
#: Mot de passe SMTP saisi sur la machine (0.2.3, A15, G3) : espaces, guillemets, dièse, dollar
#: permis (mots de passe d'application) ; seuls les caractères de contrôle et les séparateurs de
#: ligne (U+0085, U+2028…), que `splitlines()` couperait, sont refusés. Écrit dans .env par
#: `env_quote`, que Docker Compose lit tel quel. Vérifié avec `fullmatch`
SECRET_RE = re.compile("[^\x00-\x1f\x7f-\x9f  ]{1,200}")
#: Une valeur de .env : ni retour à la ligne, ni guillemet, dièse, dollar, accent grave, barre ;
#: l'apostrophe est permise hors de la première lettre (« Commune d'Exemple »)
TEXT_RE = re.compile('[^\x00-\x1f\x7f-\x9f  "\'#$`\\\\ ][^\x00-\x1f\x7f-\x9f  "#$`\\\\]{0,119}')
#: Certificat d'une instance installée à distance (S6) : Let's Encrypt, ou le certificat interne
#: du kit. Le certificat du client ne s'installe pas à distance : sa clé privée ne voyage pas.
REMOTE_TLS = ("letsencrypt", "interne")
INSTALL_PARAMS = {
    "version": VERSION_RE,
    "domaine": HOST_RE,
    "admin_email": EMAIL_RE,
    "admin_nom": TEXT_RE,
    "organisation": TEXT_RE,
    "smtp_hote": HOST_RE,
    "smtp_port": re.compile(r"^[1-9][0-9]{0,4}$"),
    "smtp_utilisateur": re.compile(r"^[^\s\"'#$`\\]{1,120}$"),
    "smtp_expediteur": TEXT_RE,
    "sans_courriel": re.compile(r"^(oui|non)$"),
    "certificat": re.compile(rf"^({'|'.join(REMOTE_TLS)})$"),
}
INSTALL_REQUIRED = ("version", "domaine", "admin_email", "admin_nom", "organisation")


def check_install(params: dict) -> dict:
    extra = set(params) - set(INSTALL_PARAMS)
    if extra:
        raise Refused(f"installer-instance : paramètre inattendu ({', '.join(sorted(extra))})")
    for key in INSTALL_REQUIRED:
        if not params.get(key):
            raise Refused(f"installer-instance : « {key} » manquant")
    for key, value in params.items():
        if not INSTALL_PARAMS[key].fullmatch(str(value)):
            raise Refused(f"installer-instance : « {key} » invalide")
    if not 1 <= int(params.get("smtp_port", 587)) <= 65535:
        raise Refused("installer-instance : port SMTP invalide")
    return params


def can_start(params: dict) -> bool:
    """Sans mot de passe SMTP (jamais transmis), l'instance ne démarre que si l'opérateur a
    choisi une évaluation sans courriel (liens de connexion au journal de la machine)."""
    return params.get("sans_courriel") == "oui"


#: Nom du projet Compose du kit (« name: » de docker-compose.yml) : ses volumes s'appellent
#: setline_db-data, setline_storage…
KIT_PROJECT = "setline"


def _docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        timeout=30,
        stdin=subprocess.DEVNULL,
    )


def check_volumes() -> None:
    """#245 : un volume laissé par une ancienne pile du même projet Compose serait repris tel
    quel (PostgreSQL saute alors son initialisation, et le .env neuf ne correspond plus à la
    base). L'installation est refusée avant toute écriture ; rien n'est supprimé d'office."""
    try:
        done = _docker("volume", "ls", "--format", "{{.Name}}")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(f"Docker ne répond pas : volumes non vérifiés ({exc})") from exc
    if done.returncode != 0:
        raise Refused("Docker ne répond pas : volumes non vérifiés")
    found = sorted(n for n in done.stdout.split() if n.startswith(KIT_PROJECT + "_"))
    if not found:
        return
    dates = {}
    try:
        info = _docker("volume", "inspect", "--format", "{{.Name}} {{.CreatedAt}}", *found)
        for line in info.stdout.splitlines():
            name, _, created = line.partition(" ")
            dates[name] = created[:10]
    except (OSError, subprocess.TimeoutExpired):
        pass
    listed = ", ".join(f"{n} (créé le {dates[n]})" if dates.get(n) else n for n in found)
    raise Refused(
        f"volumes Docker d'une ancienne instance « {KIT_PROJECT} » déjà sur la machine : {listed}."
        " L'installation les reprendrait avec d'autres mots de passe. Pour les garder : rien à"
        " faire, l'installation reste refusée ; pour les retirer (après sauvegarde, sans retour) :"
        f" docker volume rm {' '.join(found)}"
    )


def plan_installer(params):
    check_install(params)
    if (KIT_TARGET / ".env").exists():
        raise Refused(f"une instance est déjà installée dans {KIT_TARGET}")
    if shutil.which("docker") is None:
        raise Refused("Docker n'est pas installé sur cette machine")
    check_volumes()
    # Les images viennent du zip (docker load, A11) : aucun « docker login » sur la machine
    return [compose(KIT_TARGET, "up", "-d")] if can_start(params) else []


def env_quote(value: str) -> str:
    """Une valeur que Docker Compose lit telle quelle dans .env (A15, G3) : entre apostrophes
    (aucune substitution de « $ ») ; entre guillemets si elle contient une apostrophe."""
    if "'" not in value:
        return f"'{value}'"
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$")
    return f'"{escaped}"'


def env_unquote(raw: str) -> str:
    """Inverse de `env_quote` ; une valeur sans guillemets est rendue sans espaces autour."""
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1]
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return re.sub(r"\\(.)", r"\1", raw[1:-1]).replace("$$", "$")
    return raw


def set_env(text: str, values: dict, note: str = "Installée depuis la Console Setlines") -> str:
    """Remplace les lignes KEY=… de .env.example ; ajoute celles qui manquent."""
    # « \n » seul : splitlines() couperait aussi sur U+2028 et consorts (revue du lot CI, M1)
    lines, seen = text.split("\n"), set()
    if lines and lines[-1] == "":
        lines.pop()
    for index, line in enumerate(lines):
        key = line.split("=", 1)[0]
        if "=" in line and not line.startswith("#") and key in values:
            lines[index] = f"{key}={values[key]}"
            seen.add(key)
    extra = [f"{k}={v}" for k, v in values.items() if k not in seen]
    if extra:
        lines += ["", f"# {note}", *extra]
    return "\n".join(lines) + "\n"


def env_keys(text: str) -> set[str]:
    return {
        line.split("=", 1)[0]
        for line in text.split("\n")
        if "=" in line and not line.lstrip().startswith("#")
    }


def write_env(path: Path, text: str) -> None:
    """.env réécrit d'un coup, lisible de root seul."""
    tmp = path.with_name(".env.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    tmp.replace(path)


def _secret(size: int = 40) -> str:
    import secrets

    return secrets.token_urlsafe(size)[:size]


#: Une valeur de réglage secrète dans une sortie de script (#187) : masquée avant tout envoi
SECRET_LINE = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:PASSWORD|PASSPHRASE|SECRET|TOKEN|KEY)[A-Z0-9_]*)\s*[=:]\s*(\S+)"
)


def redact(text: str) -> str:
    """Les sorties de scripts remontent à la console (4 000 caractères, lisibles des auditeurs) :
    aucun secret n'y passe, même si un script l'écrit par mégarde."""
    text = SECRET_LINE.sub(lambda m: f"{m.group(1)}=***", text)
    return re.sub(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)",
        "[clé privée masquée]",
        text,
        flags=re.S,
    )


def openssl3() -> str:
    """OpenSSL 3 ou plus : `pkeyutl -rawin` (Ed25519) n'existe pas avant (B5, A5)."""
    openssl = shutil.which("openssl")
    if openssl is None:
        raise Refused("openssl est requis pour vérifier la signature du kit (paquet openssl)")
    try:
        done = subprocess.run(
            [openssl, "version"],
            capture_output=True,
            text=True,
            timeout=10,
            stdin=subprocess.DEVNULL,
        )
        line = done.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        line = ""
    found = re.match(r"OpenSSL (\d+)\.", line)
    if not found or int(found.group(1)) < 3:
        raise Refused(
            f"OpenSSL 3 est requis pour vérifier la signature de l'éditeur (ici : "
            f"{line[:40] or 'version inconnue'}) : Ubuntu 22.04 ou Debian 12 au moins"
        )
    return openssl


def verify_signature(data: Path, signature: bytes) -> bool:
    """Signature Ed25519 brute de l'éditeur sur un fichier, avec la clé qu'embarque l'agent.
    `openssl pkeyutl` : la bibliothèque standard de Python ne vérifie pas l'Ed25519."""
    if not KIT_PUBLIC_KEY.strip():
        raise Refused("kit non signé : cet agent ne connaît pas la clé de l'éditeur")
    openssl = openssl3()
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        key, sig = Path(folder) / "cle.pem", Path(folder) / "sig"
        key.write_text(KIT_PUBLIC_KEY.strip() + "\n")
        sig.write_bytes(signature)
        command = [openssl, "pkeyutl", "-verify", "-pubin", "-inkey", str(key), "-rawin"]
        command += ["-in", str(data), "-sigfile", str(sig)]
        try:
            done = subprocess.run(
                command, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL
            )
        except subprocess.TimeoutExpired:
            return False
    return done.returncode == 0


def verify_manifest(manifest, signature, version: str) -> dict:
    """Empreintes du manifeste, si sa signature est celle de l'éditeur (#187) ; Refused sinon."""
    if not KIT_PUBLIC_KEY.strip():
        raise Refused("kit non signé : cet agent ne connaît pas la clé de l'éditeur")
    if not isinstance(manifest, str) or not isinstance(signature, str) or not manifest:
        raise Refused("kit non signé : la console ne sert pas de manifeste signé")
    import base64
    import tempfile

    try:
        raw = base64.b64decode(signature, validate=True)
    except ValueError as exc:
        raise Refused("signature du kit illisible") from exc
    with tempfile.TemporaryDirectory() as folder:
        message = Path(folder) / "manifeste.json"
        message.write_text(manifest)
        good = verify_signature(message, raw)
    if not good:
        raise Refused("signature du kit refusée : fichiers non publiés par l'éditeur")
    try:
        data = json.loads(manifest)
    except ValueError as exc:
        raise Refused("manifeste du kit illisible") from exc
    files = data.get("files") if isinstance(data, dict) else None
    if data.get("version") != version or not isinstance(files, dict):
        raise Refused("le manifeste signé ne décrit pas cette version")
    return files


# --- Kit par son zip : mise à jour sur place (0.2.3, A10, A16, S4) et installation (A11) ---
#
# Le zip publié contient tout : images (docker load, aucun « docker login »), compose, scripts,
# guides, agent, et la liste des empreintes signée par l'éditeur (SHA256SUMS.sig), vérifiée avec
# la clé que porte l'agent. Le zip est ouvert à côté du kit ; rien ne change dans l'instance avant
# que tout soit vérifié, sauvegardé et chargé. Puis les fichiers sont remplacés sur place (jamais
# .env, sauvegardes ni certificats), l'instance redémarre et répond dans sa nouvelle version, ou
# l'agent revient à la précédente. Si la version refusée avait un autre schéma de base (migration),
# la sauvegarde prise juste avant est remise (S4) ; l'échec remonte à la console, qui alerte.

KIT_UPDATE = "mettre-a-jour-kit"
#: Une version gardée dans le dossier du kit, pour revenir en arrière
PREVIOUS_DIR = ".version-precedente"
#: Jamais remplacés ni copiés par une mise à jour : réglages, sauvegardes, certificats du client
#: Gardés à la mise à jour, jamais copiés ni remplacés ; « copie » : clé SSH et empreinte du
#: serveur de la copie des sauvegardes (1.0.7)
KIT_KEEP = (".env", ".env.tmp", "sauvegardes", "certs", "copie", PREVIOUS_DIR)
#: Certificat du client et autorité interne, déposés dans certs/ sur la machine : jamais
#: remplacés ni copiés ; les autres fichiers de certs/ livrés par le kit (LISEZMOI.txt) le sont
CLIENT_CERTS = ("cert.pem", "key.pem", "autorite-setlines.crt")
KIT_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
#: Délai pour que l'instance réponde dans sa nouvelle version, en secondes
HEALTH_WAIT = 300
#: Au-delà de ce que le kit occupe une fois ouvert, et que ses images occupent dans Docker
SPACE_MARGIN = 512 * 1024 * 1024
#: Secrets apparus avec une version : créés sur la machine s'ils manquent au .env
NEW_SECRETS = {
    "POSTGRES_APP_PASSWORD": 40,
    "POSTGRES_BACKUP_PASSWORD": 40,
    "SETLINE_MANAGEMENT_TOKEN": 48,
}
#: Reprises d'un téléchargement interrompu, dans une même action
DOWNLOAD_TRIES = 5
DOWNLOAD_PAUSE = 10


def version_key(version: str) -> tuple:
    """0.2.3-rc.2 < 0.2.3 < 0.2.4 ; ordre des versions publiées."""
    main, _, rc = version.partition("-rc.")
    numbers = tuple(int(n) for n in main.split("."))
    tail = tuple(int(n) for n in rc.split(".")) if rc else (float("inf"),)
    return numbers + tail


def mo(size: int) -> str:
    return f"{size / 1024 / 1024:.0f} Mo"


def free_bytes(path: Path) -> int:
    while not path.exists() and path != path.parent:
        path = path.parent
    return shutil.disk_usage(path).free


def docker_root() -> Path | None:
    try:
        done = _docker("info", "--format", "{{.DockerRootDir}}")
    except (OSError, subprocess.TimeoutExpired):
        return None
    root = Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None
    return root if root is not None and root.is_dir() else None


def check_space(where: Path, need: int, images: int = 0) -> None:
    """Espace libre pour ouvrir le kit (`need`) et charger ses images dans Docker (trois fois
    leur taille compressée) ; refus avant toute écriture, avec ce qu'il faut libérer."""
    need += SPACE_MARGIN
    free = free_bytes(where)
    root = docker_root() if images else None
    docker_need = images * 3 + SPACE_MARGIN if root is not None else 0
    if root is not None:
        probe = where
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        if probe.stat().st_dev == root.stat().st_dev:
            need, docker_need = need + images * 3, 0
    if free < need:
        raise Refused(
            f"espace libre insuffisant dans {where.parent if not where.exists() else where} :"
            f" {mo(free)} libres, {mo(need)} nécessaires"
        )
    if docker_need and free_bytes(root) < docker_need:
        raise Refused(
            f"espace libre insuffisant pour les images dans {root} :"
            f" {mo(free_bytes(root))} libres, {mo(docker_need)} nécessaires"
        )


def sha256_file(path: Path) -> str | None:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return None
    return digest.hexdigest()


def _member(name: str) -> bool:
    parts = name.split("/")
    return all(KIT_SEGMENT.fullmatch(p) and p not in (".", "..") for p in parts)


def open_kit(zip_path: Path, staging: Path, expected: str | None = None) -> tuple[Path, str]:
    """Ouvre le zip dans `staging` et vérifie tout : signature du zip (s'il a son .sig à côté),
    puis la liste des empreintes signée par l'éditeur, puis chaque fichier. Rend le dossier du kit
    ouvert et sa version. Refused sinon ; rien n'est écrit ailleurs que dans `staging`."""
    import stat
    import zipfile

    if not zip_path.is_file():
        raise Refused(f"zip du kit introuvable : {zip_path}")
    side = zip_path.with_name(zip_path.name + ".sig")
    if side.is_file() and not verify_signature(zip_path, side.read_bytes()):
        raise Refused("signature du zip refusée : kit non publié par l'éditeur, ou modifié")
    try:
        archive = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise Refused(f"zip du kit illisible : {exc}") from exc
    with archive:
        infos = archive.infolist()
        tops = {i.filename.split("/", 1)[0] for i in infos}
        top = tops.pop() if len(tops) == 1 else ""
        if not re.fullmatch(r"setline-kit-[0-9A-Za-z.-]{5,40}", top):
            raise Refused("ce zip n'est pas un kit Setlines (dossier setline-kit-X attendu)")
        files = [i for i in infos if not i.is_dir()]
        for info in files:
            mode = info.external_attr >> 16
            if not _member(info.filename) or stat.S_ISLNK(mode):
                raise Refused(f"fichier refusé dans le zip : {info.filename[:120]}")
        total = sum(i.file_size for i in files)
        images = sum(i.file_size for i in files if i.filename == f"{top}/images.tar.gz")
        shutil.rmtree(staging, ignore_errors=True)
        check_space(staging, total, images)
        staging.mkdir(parents=True, mode=0o700)
        for info in files:
            target = staging / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    folder = staging / top
    sums, sums_sig = folder / "SHA256SUMS", folder / "SHA256SUMS.sig"
    if not sums.is_file() or not sums_sig.is_file():
        raise Refused("kit non signé : SHA256SUMS ou SHA256SUMS.sig absent")
    if not verify_signature(sums, sums_sig.read_bytes()):
        raise Refused("signature du kit refusée : fichiers non publiés par l'éditeur")
    listed = {}
    for line in sums.read_text().splitlines():
        digest, _, name = line.partition("  ")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not _member(name):
            raise Refused("liste des empreintes du kit illisible")
        listed[name] = digest
    present = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} - {
        "SHA256SUMS",
        "SHA256SUMS.sig",
    }
    if present != set(listed):
        raise Refused("fichiers du kit différents de la liste signée par l'éditeur")
    for name, digest in listed.items():
        if sha256_file(folder / name) != digest:
            raise Refused(f"empreinte différente de la liste signée : {name}")
    try:
        version = (folder / "VERSION").read_text().strip()
    except OSError:
        version = ""
    # Dossier du socle ou de la Pro (setline-kit-pro-X, 1.0.3)
    if not VERSION_RE.fullmatch(version) or top not in (
        f"setline-kit-{version}",
        f"setline-kit-pro-{version}",
    ):
        raise Refused("version du kit illisible")
    # Le nom du dossier dit l'édition ; le MANIFESTE signé la confirme (relecture sécurité 1.0.3)
    pro_folder = top == f"setline-kit-pro-{version}"
    if pro_folder != (manifest_field(folder / "MANIFESTE", "edition") == "pro"):
        raise Refused("édition du kit incohérente : dossier et MANIFESTE ne disent pas la même")
    if expected and version != expected:
        raise Refused(f"ce zip est la version {version}, pas {expected}")
    for name in ("docker-compose.yml", ".env.example", "images.tar.gz", "MANIFESTE"):
        if name not in listed:
            raise Refused(f"kit incomplet : {name} absent")
    return folder, version


def manifest_field(path: Path, key: str) -> str:
    """Une ligne « clé=valeur » du MANIFESTE de livraison (schema=…, version=…)."""
    try:
        for line in path.read_text().splitlines():
            if line.startswith(key + "="):
                return line[len(key) + 1 :].strip()
    except OSError:
        pass
    return ""


def action_env() -> dict:
    env = {
        "PATH": os.environ.get("PATH", "/usr/sbin:/usr/bin:/sbin:/bin"),
        "SETLINE_ROOT": str(ROOT),
        "HOME": os.environ.get("HOME", "/root"),
    }
    for key in ("VERIFIER_INSECURE", "SETLINE_SANS_SYSTEMD", "DOCKER", "DOCKER_HOST"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def _step(command: list[str], out: list[str], timeout: int) -> int:
    """Une commande d'une procédure du kit : sortie gardée (sans secret), code rendu."""
    try:
        done = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=action_env(),
            cwd="/",
        )
    except subprocess.TimeoutExpired:
        out.append(f"délai dépassé ({timeout} s) : {' '.join(command[:4])}")
        return 124
    except OSError as exc:
        out.append(f"{command[0]} : {exc}")
        return 127
    text = redact((done.stdout + done.stderr).strip())
    if text:
        out.append(text[-1500:])
    return done.returncode


def kit_backup(kit: Path, out: list[str]) -> str | None:
    """Sauvegarde avant mise à jour ; rend le nom de l'archive créée."""
    folder = kit_backup_dir(kit)
    before = {a["name"] for a in archives_of(folder, 10000)}
    if _step(compose(kit, "exec", "-T", "backup", "sh", "/deploy/backup.sh"), out, 3600) != 0:
        return None
    made = [a["name"] for a in archives_of(folder, 20) if a["name"] not in before]
    return made[0] if made else None


def _kit_entries(folder: Path):
    """Fichiers d'un dossier du kit, hors réglages, sauvegardes, certificats et version gardée."""
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if relative.parts[0] in KIT_KEEP or not path.is_file() or path.is_symlink():
            continue
        yield path, relative


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.nouveau")
    shutil.copyfile(source, tmp)
    os.chmod(tmp, 0o755 if target.suffix in (".sh", ".py") else 0o644)
    os.replace(tmp, target)


def save_previous(kit: Path) -> Path:
    """Garde la version en place (sans ses images, déjà dans Docker) pour revenir en arrière."""
    previous = kit / PREVIOUS_DIR
    shutil.rmtree(previous, ignore_errors=True)
    previous.mkdir(mode=0o700)
    for path, relative in _kit_entries(kit):
        if relative.as_posix() == "images.tar.gz":
            continue
        _copy(path, previous / relative)
    shutil.copy2(kit / ".env", previous / ".env")
    os.chmod(previous / ".env", 0o600)
    return previous


def install_files(source: Path, kit: Path) -> None:
    """Fichiers du kit ouvert, copiés sur place ; .env, sauvegardes et certificats intacts
    (certs/LISEZMOI.txt, livré par le kit, suit sa version)."""
    for path, relative in _kit_entries(source):
        _copy(path, kit / relative)
    certs = source / "certs"
    if certs.is_dir():
        for path in sorted(certs.iterdir()):
            if path.is_file() and not path.is_symlink() and path.name not in CLIENT_CERTS:
                _copy(path, kit / "certs" / path.name)


def restore_previous(kit: Path) -> None:
    previous = kit / PREVIOUS_DIR
    for path, relative in _kit_entries(previous):
        _copy(path, kit / relative)
    if (previous / ".env").is_file():
        write_env(kit / ".env", (previous / ".env").read_text())


def updated_env(current: str, example: str, version: str) -> tuple[str, list[str]]:
    """Le .env de l'instance, en nouvelle version : SETLINE_VERSION, et les réglages apparus
    avec cette version (valeur d'exemple, ou secret créé ici). Rien d'autre ne change."""
    present = env_keys(current)
    values, added = {"SETLINE_VERSION": version}, []
    if "SETLINE_BACKUP_PATH" not in present:
        # Kit d'avant la 0.2.3 : ses sauvegardes restent où elles sont (./sauvegardes du kit),
        # pas dans le dossier par défaut des nouvelles installations
        values["SETLINE_BACKUP_PATH"] = "./sauvegardes"
    for line in example.split("\n"):
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if key in present or key in values:
            continue
        if key in NEW_SECRETS:
            values[key] = _secret(NEW_SECRETS[key])
        elif value.strip():
            values[key] = value
        else:
            continue
        added.append(key)
    return set_env(current, values, f"Ajoutés par la mise à jour vers {version}"), added


def kit_health(kit: Path) -> dict | None:
    """/api/health de l'instance, par la machine elle-même (A21)."""
    try:
        code, text = http_request(
            kit_local_url(kit) + "/api/health",
            "GET",
            None,
            {"User-Agent": f"setline-agent/{VERSION}"},
            5,
        )
        data = json.loads(text) if code == 200 and text else None
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def wait_health(kit: Path, version: str, seconds: int | None = None) -> str:
    """Attend que l'instance réponde dans `version`, base comprise ; « » si c'est le cas,
    sinon ce qu'on a vu."""
    seconds = HEALTH_WAIT if seconds is None else seconds
    deadline = time.monotonic() + seconds
    seen = "ne répond pas"
    while True:
        data = kit_health(kit)
        if data is not None:
            if data.get("version") == version and data.get("database") == "ok":
                return ""
            seen = f"répond en version {data.get('version')} (base : {data.get('database')})"
        if time.monotonic() >= deadline:
            return f"l'instance {seen} après {max(1, seconds // 60)} min"
        time.sleep(5)


def bundled_agent(kit: Path, out: list[str]) -> None:
    """L'agent livré avec le kit remplace celui qui tourne, s'il est plus récent."""
    global RESTART
    bundled = kit / "agent" / "setline-agent.py"
    try:
        content = bundled.read_text()
    except OSError:
        return
    found = AGENT_VERSION_RE.search(content)
    if not found or int(found.group(1)) <= int(VERSION):
        return
    version = found.group(1)
    if bundled.resolve() == agent_path():
        # L'agent est celui du kit : déjà remplacé avec les fichiers ; le service repart
        RESTART = True
        out.append(f"Agent {version} livré avec le kit : redémarrage du service")
        return
    if load_config() is None:
        me = agent_path()
        shutil.copy2(me, previous_path(me))
        _copy(bundled, me)
        out.append(f"Agent {version} livré avec le kit, installé ({me})")
        return
    try:
        install_agent(content, version)
        out.append(f"Agent {version} livré avec le kit : redémarrage, essai de 10 min")
    except Refused as exc:
        out.append(f"Agent du kit non installé : {exc}")


def update_kit(zip_path: Path, expected: str | None = None) -> dict:
    """Met à jour l'instance du kit avec le zip (A10). Refused tant que rien n'a changé ;
    ensuite, rend toujours un résultat, avec retour arrière en cas d'échec (S4)."""
    kit = _kit()
    out: list[str] = []
    current = env_value(kit / ".env", "SETLINE_VERSION")
    staging = kit.parent / f".{kit.name}-nouveau"
    folder, version = open_kit(zip_path, staging, expected)
    try:
        # Édition gardée (1.0.3) : un kit du socle sur une instance Pro lui retirerait ses images
        # et ses migrations Pro (revenir au socle se fait par la restauration d'une sauvegarde) ;
        # passer du socle à la Pro reste permis, même à version égale (guide d'installation, § 7).
        # Un kit sans édition (avant la 0.6.0) est celui du socle
        installed = manifest_field(kit / "MANIFESTE", "edition") or "socle"
        offered = manifest_field(folder / "MANIFESTE", "edition") or "socle"
        if installed == "pro" and offered != "pro":
            raise Refused(
                f"kit du socle pour une instance Pro : rien n'a changé ; mettre à jour avec le kit"
                f" Pro de la version {version}"
            )
        to_pro = installed == "socle" and offered == "pro"
        if version == current and not to_pro:
            raise Refused(f"instance déjà en version {version}")
        if VERSION_RE.fullmatch(current) and version_key(version) < version_key(current):
            raise Refused(
                f"version {version} plus ancienne que {current} : revenir en arrière se fait"
                " par la restauration d'une sauvegarde"
            )
        out.append(f"Kit {version} vérifié : signature de l'éditeur et empreintes")
        archive = kit_backup(kit, out)
        if archive is None:
            raise Refused(
                "sauvegarde avant mise à jour impossible (instance arrêtée ?) : rien n'a changé"
            )
        out.append(f"Sauvegarde prise : {archive}")
        if _step(["docker", "load", "-i", str(folder / "images.tar.gz")], out, 1800) != 0:
            raise Refused("images du kit non chargées : rien n'a changé")
        old_schema = manifest_field(kit / "MANIFESTE", "schema")
        new_schema = manifest_field(folder / "MANIFESTE", "schema")
        # À partir d'ici l'instance change : tout échec revient à la version en place
        save_previous(kit)
        install_files(folder, kit)
        text, added = updated_env(
            (kit / ".env").read_text(), (folder / ".env.example").read_text(), version
        )
        write_env(kit / ".env", text)
        if added:
            out.append("Réglages ajoutés au .env : " + ", ".join(added))
        code = _step(compose(kit, "up", "-d", "--remove-orphans"), out, 1800)
        problem = "démarrage refusé par Docker Compose" if code else wait_health(kit, version)
        details = {"de": current, "vers": version, "sauvegarde": archive}
        if not problem:
            bundled_agent(kit, out)
            message = f"Instance en version {version} (avant : {current}), sauvegarde {archive}"
            out.append(message)
            return {"ok": True, "message": message, "details": details, "output": out}
        out.append(f"Échec : {problem}. Retour à la version {current}")
        restore_previous(kit)
        restored = None
        if old_schema != new_schema:
            # S4 : la nouvelle version a pu migrer la base ; la sauvegarde d'avant est remise
            # Le script de la version remise : restaurer.sh si elle précède la 1.1.4
            script = renamed(kit / RESTORE_INSTANCE, kit / PREVIOUS_DIR)
            command = ["sh", str(script), "kit", str(kit), archive]
            restored = _step(command, out, 3600) == 0
        else:
            _step(compose(kit, "up", "-d", "--remove-orphans"), out, 1800)
        back = wait_health(kit, current) if VERSION_RE.fullmatch(current) else ""
        message = f"Mise à jour vers {version} en échec ({problem}) : retour à la version {current}"
        if restored:
            message += f", sauvegarde {archive} remise (la base avait changé)"
        elif restored is False:
            message += f" ; la sauvegarde {archive} n'a pas pu être remise : intervenir"
        if back:
            message += f" ; après le retour, {back} : intervenir"
        out.append(message)
        details.update(retour=True, sauvegarde_remise=bool(restored))
        return {"ok": False, "message": message, "details": details, "output": out}
    finally:
        shutil.rmtree(staging, ignore_errors=True)


#: Résultat de la dernière procédure du kit (mise à jour, installation), lu par son compte rendu
_outcome: dict = {}


def plan_kit_update(params):
    """« fichier » : lancée à la main avec un zip ; « version » : remise par la console (A16)."""
    keys = set(params)
    if keys == {"fichier"}:
        path = Path(str(params["fichier"]))
        if not KIT_ZIP_RE.fullmatch(path.name):
            raise Refused("zip du kit attendu : setline-kit-X.Y.Z.zip ou setline-kit-pro-X.Y.Z.zip")
    elif keys - {"courriel", "licence"} == {"version"}:
        # « courriel » : l'adresse que la console prévient avant et après ; « licence » (1.0.3) :
        # celle sous laquelle la console remet le kit Pro d'une instance Pro ; l'agent les ignore
        if "licence" in params and not re.fullmatch(r"lic-[0-9a-f]{12}", str(params["licence"])):
            raise Refused("mettre-a-jour-kit : licence invalide")
        if not VERSION_RE.fullmatch(str(params["version"])):
            raise Refused("mettre-a-jour-kit : version attendue de la forme 0.2.3")
        if "courriel" in params and not EMAIL_RE.fullmatch(str(params["courriel"])):
            raise Refused("mettre-a-jour-kit : adresse invalide")
    else:
        raise Refused("mettre-a-jour-kit : un zip (à la main) ou une version (console)")
    _kit()
    return []


# Kit du socle ou de la Pro (setline-kit-pro-X.Y.Z.zip, 1.0.3 : refusé jusque-là, l'instance Pro ne
# pouvait pas se mettre à jour, même à la main)
KIT_ZIP_RE = re.compile(r"^setline-kit-(pro-)?\d+\.\d+\.\d+(-rc\.\d+(\.\d+)?)?\.zip$")


def prepare_kit_update(params):
    _outcome.clear()
    out: list[str] = []
    if "version" in params:
        config = load_config()
        if config is None:
            raise Refused("agent non enrôlé")
        zip_path = download_kit(config, params["version"], out)
        expected = params["version"]
    else:
        zip_path, expected = Path(params["fichier"]), None
    result = update_kit(zip_path, expected)
    result["output"] = out + result["output"]
    if "version" in params and result["ok"]:
        # Le zip reçu de la console n'a plus d'usage : la place est rendue
        for path in (zip_path, zip_path.with_name(zip_path.name + ".sig")):
            path.unlink(missing_ok=True)
    _outcome.update(result)


def result_kit_update(params, ok):
    if not _outcome:
        return ok, {}, None
    details = {**_outcome["details"], "output": "\n".join(_outcome["output"])[-OUTPUT_TAIL:]}
    return ok and _outcome["ok"], details, _outcome["message"]


def downloads() -> Path:
    return STATE / "telechargements"


def download_kit(config: dict, version: str, out: list[str]) -> Path:
    """Le zip d'une version, servi par la console (A16, A11) : espace vérifié d'abord, reprise
    d'un téléchargement interrompu, empreinte contrôlée ; signature vérifiée ensuite (open_kit)."""
    import base64

    try:
        info = call(config, "POST", "/api/agents/kits", {"version": version})
    except ConsoleError as exc:
        raise Refused(f"kit {version} non servi par la console : {exc}") from exc
    size, digest = int(info.get("size") or 0), str(info.get("sha256") or "")
    if info.get("version") != version or size <= 0 or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise Refused("la console ne décrit pas ce kit")
    folder = downloads()
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    target = folder / f"setline-kit-{version}.zip"
    part = target.with_name(target.name + ".part")
    for other in folder.iterdir():
        if not other.name.startswith(target.name):
            other.unlink(missing_ok=True)
    if not (target.is_file() and target.stat().st_size == size and sha256_file(target) == digest):
        have = part.stat().st_size if part.is_file() else 0
        if have > size:
            part.unlink()
            have = 0
        # Le reste du zip, puis le kit ouvert à côté et ses images dans Docker
        check_space(folder, (size - have) + size, size)
        if have:
            out.append(f"Reprise du téléchargement à {mo(have)} sur {mo(size)}")
        for attempt in range(1, DOWNLOAD_TRIES + 1):
            try:
                fetch(config, f"/api/agents/kits/{version}/zip", part)
                break
            except ConsoleError as exc:
                got = part.stat().st_size if part.is_file() else 0
                if attempt == DOWNLOAD_TRIES:
                    raise Refused(
                        f"téléchargement du kit interrompu à {mo(got)} sur {mo(size)} ({exc}) :"
                        " il reprendra là à la prochaine demande"
                    ) from exc
                out.append(f"Téléchargement interrompu à {mo(got)} ({exc}) : reprise")
                time.sleep(DOWNLOAD_PAUSE * attempt)
        if part.stat().st_size != size or sha256_file(part) != digest:
            part.unlink(missing_ok=True)
            raise Refused("zip reçu différent de celui de la console (empreinte) : à redemander")
        os.replace(part, target)
    signature = info.get("signature")
    if isinstance(signature, str) and signature:
        try:
            target.with_name(target.name + ".sig").write_bytes(
                base64.b64decode(signature, validate=True)
            )
        except ValueError as exc:
            raise Refused("signature du zip illisible") from exc
    out.append(f"Kit {version} reçu de la console ({mo(size)})")
    return target


def prepare_installer(params):
    """A11 : le zip de la version est remis par la console, vérifié (signature de l'éditeur),
    ses images chargées (aucun « docker login ») et ses fichiers écrits dans KIT_TARGET ; .env est
    préparé ici. Les secrets (base, clé, phrase des sauvegardes, jeton de gestion) naissent sur la
    machine et n'en sortent pas (B11) : l'administrateur relève la phrase dans Réglages."""
    _outcome.clear()
    config = load_config()
    if config is None:
        raise Refused("agent non enrôlé")
    out: list[str] = []
    zip_path = download_kit(config, params["version"], out)
    staging = KIT_TARGET.parent / f".{KIT_TARGET.name}-nouveau"
    try:
        folder, version = open_kit(zip_path, staging, params["version"])
        out.append(f"Kit {version} vérifié : signature de l'éditeur et empreintes")
        if _step(["docker", "load", "-i", str(folder / "images.tar.gz")], out, 1800) != 0:
            raise Refused("images du kit non chargées : rien n'est installé")
        KIT_TARGET.mkdir(parents=True, exist_ok=True)
        os.chmod(KIT_TARGET, 0o750)
        install_files(folder, KIT_TARGET)
        example = (folder / ".env.example").read_text()
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    for path in (zip_path, zip_path.with_name(zip_path.name + ".sig")):
        path.unlink(missing_ok=True)
    values = {
        "SETLINE_VERSION": params["version"],
        "SETLINE_PUBLIC_URL": f"https://{params['domaine']}",
        "SETLINE_DOMAIN": params["domaine"],
        "SETLINE_ADMIN_EMAIL": params["admin_email"],
        "SETLINE_ADMIN_NAME": params["admin_nom"],
        "SETLINE_ORGANISATION": params["organisation"],
        "POSTGRES_PASSWORD": _secret(40),
        # Logins de la base (B-19, rc.26) : API sans privilège, sauvegarde en lecture seule
        "POSTGRES_APP_PASSWORD": _secret(40),
        "POSTGRES_BACKUP_PASSWORD": _secret(40),
        "SETLINE_SECRET_KEY": _secret(60),
        "BACKUP_PASSPHRASE": _secret(40),
        # Connexion de gestion : jeton présent, aucune portée ; l'administrateur accorde
        "SETLINE_MANAGEMENT_TOKEN": _secret(48),
        "SETLINE_MANAGEMENT_SCOPES": "",
        # S6 : Let's Encrypt, ou le certificat interne du kit (Caddy « tls internal »)
        "SETLINE_TLS": params.get("certificat", "letsencrypt"),
        "COMPOSE_PROFILES": "https",
        "SETLINE_LINKS_IN_LOG": "true" if can_start(params) else "false",
    }
    for key, env in (
        ("smtp_hote", "SETLINE_SMTP_HOST"),
        ("smtp_port", "SETLINE_SMTP_PORT"),
        ("smtp_utilisateur", "SETLINE_SMTP_USER"),
        ("smtp_expediteur", "SETLINE_SMTP_FROM"),
    ):
        if params.get(key):
            values[env] = params[key]
    env_path = KIT_TARGET / ".env"
    fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(set_env(example, values))
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "installation.json").write_text(
        json.dumps({"version": params["version"], "source": "console", "at": now_iso()})
    )
    # L'agent suit désormais cette instance : disposition « kit »
    config["kit"] = str(KIT_TARGET)
    save_config(config)
    _outcome.update(output=out)


#: Ce que dit le compte rendu d'une installation, sans jamais montrer un secret (B11)
SECRETS_STAY = (
    "La clé de l'application et la phrase des sauvegardes restent sur la machine :"
    " l'administrateur relève la phrase dans Réglages et la range au coffre."
)


def result_installer(params, ok):
    output = "\n".join(_outcome.get("output") or [])
    if not ok:
        return ok, {"output": output} if output else {}, None
    details = {"dossier": str(KIT_TARGET), "certificat": params.get("certificat", "letsencrypt")}
    if output:
        details["output"] = output
    if can_start(params):
        problem = wait_health(KIT_TARGET, params["version"])
        if problem:
            return False, details, f"Instance installée, mais {problem} : docker compose logs"
        return (
            True,
            details,
            (
                f"Instance installée et démarrée : https://{params['domaine']} (liens de"
                f" connexion au journal de la machine : évaluation sans courriel). {SECRETS_STAY}"
            ),
        )
    return (
        True,
        details,
        (
            "Instance préparée, non démarrée : sur la machine, « sudo setline-agent smtp »"
            f" saisit le mot de passe SMTP et la démarre. {SECRETS_STAY}"
        ),
    )


#: Actions d'une instance du kit, et de la machine vide (lot CG) : même forme que ACTIONS ;
#: « kit:x » désigne un fichier du kit, « self » ce fichier-ci
KIT_ACTIONS = {
    "sauvegarde": (
        ("kit:docker-compose.yml", "kit:backup.sh"),
        None,
        plan_kit_sauvegarde,
        None,
        False,
        3600,
    ),
    "redemarrer": (
        ("kit:docker-compose.yml",),
        None,
        plan_kit_redemarrer,
        None,
        False,
        600,
    ),
    "restauration": (
        (
            f"kit:{RESTORE_INSTANCE}",
            "kit:restore.sh",
            "kit:backup.sh",
            "kit:docker-compose.yml",
        ),
        None,
        plan_kit_restauration,
        result_restauration,
        True,
        3600,
    ),
    # 0.2.3 (A10, A16) : à la main avec le zip, ou remis par la console ; seconde confirmation
    KIT_UPDATE: (
        ("self",),
        prepare_kit_update,
        plan_kit_update,
        result_kit_update,
        True,
        7200,
    ),
    AGENT_UPDATE: AGENT_ACTION,
}
BARE_ACTIONS = {
    "installer-instance": (
        ("self",),
        prepare_installer,
        plan_installer,
        result_installer,
        True,
        3600,
    ),
    AGENT_UPDATE: AGENT_ACTION,
}


def layout() -> str:
    """« ovh » : VPS installé par deploy/ovh ; « kit » : instance du kit ; « aucune » sinon."""
    if (DEPLOY / "ovh" / "setline.sh").is_file() and ROOT.is_dir():
        return "ovh"
    return "kit" if kit_dir() is not None else "aucune"


def table() -> dict:
    """La liste fermée de cette machine, selon sa disposition."""
    current = layout()
    if current == "ovh":
        return ACTIONS
    if current == "kit":
        return KIT_ACTIONS
    # Sans Docker, aucune instance à installer ; l'agent se met tout de même à jour (#243)
    return BARE_ACTIONS if shutil.which("docker") else {AGENT_UPDATE: AGENT_ACTION}


def _script(ref: str) -> Path:
    if ref == "self":
        return agent_path()
    if ref.startswith("kit:"):
        return renamed(_kit() / ref[4:])
    return renamed(DEPLOY / ref)


def action_digest(name: str) -> str | None:
    """Empreinte d'une action : celle de ses scripts, dans l'ordre ; None si l'un manque."""
    actions = table()
    if name not in actions:
        return None
    parts = []
    for ref in actions[name][0]:
        try:
            digest = sha256_file(_script(ref))
        except Refused:
            return None
        if digest is None:
            return None
        parts.append(digest)
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def catalogue() -> list[dict]:
    out = []
    for name, (scripts, _p, _plan, _r, irreversible, _t) in table().items():
        digest = action_digest(name)
        if digest:
            out.append(
                {
                    "name": name,
                    "sha256": digest,
                    "scripts": list(scripts),
                    "irreversible": irreversible,
                }
            )
    return out


def announce(name: str, params: dict) -> None:
    """Instance du kit : une action demandée par la console s'annonce d'abord à l'instance, qui
    l'inscrit à son journal ; sans la portée operer de son administrateur, rien ne part."""
    targets = management_targets()
    if KIT_PILE not in targets:
        raise Refused("instance sans jeton de gestion : action refusée")
    url, token = targets[KIT_PILE]
    try:
        management_call(url, token, "POST", "actions", {"name": name, "detail": "console"})
    except ConsoleError as exc:
        if exc.status == 404:
            raise Refused(
                "portée « operer » non accordée par l'administrateur de l'instance"
            ) from exc
        raise Refused(f"instance injoignable avant l'action : {exc}") from exc


class Lock:
    """Une action à la fois sur la machine, console ou main."""

    def __init__(self):
        STATE.mkdir(parents=True, exist_ok=True)
        self.handle = open(STATE / "action.lock", "w")  # noqa: SIM115

    def __enter__(self):
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.handle.close()
            raise Refused("une autre action est en cours sur cette machine") from exc
        return self

    def __exit__(self, *_):
        fcntl.flock(self.handle, fcntl.LOCK_UN)
        self.handle.close()


def run_action(
    name: str,
    params: dict | None = None,
    expected_sha: str | None = None,
    from_console: bool = False,
) -> dict:
    """Exécute une action de la liste fermée ; rend toujours un compte rendu, jamais d'exception.
    Sur une instance du kit, une action venue de la console demande la portée operer ; lancée à
    la main sur la machine, elle ne demande rien de plus que l'accès root qu'elle suppose."""
    params = dict(params or {})
    report = {
        "name": name,
        "params": params,
        "started_at": now_iso(),
        "agent_version": VERSION,
    }
    try:
        if name not in ACTIONS and name not in KIT_ACTIONS and name not in BARE_ACTIONS:
            raise Refused(f"action inconnue : {name!r}")
        actions = table()
        if name not in actions:
            raise Refused(f"action « {name} » indisponible ici (disposition : {layout()})")
        _scripts, prepare, plan, read, _irr, timeout = actions[name]
        if from_console and name == KIT_UPDATE and "fichier" in params:
            # La console désigne une version, jamais un fichier de la machine
            raise Refused("mettre-a-jour-kit : la console ne donne qu'une version")
        commands = plan(params)
        digest = action_digest(name)
        report["script_sha256"] = digest
        if digest is None:
            raise Refused("script de l'action absent de la version installée")
        if expected_sha and not hmac.compare_digest(expected_sha, digest):
            raise Refused("empreinte des scripts différente de celle attendue par la console")
        if from_console and actions is KIT_ACTIONS:
            announce(name, params)
        with Lock():
            if prepare:
                prepare(params)
            ok, output = True, []
            env = action_env()
            for command in commands:
                try:
                    done = subprocess.run(
                        command,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        timeout=timeout,
                        env=env,
                        cwd=str(DEPLOY if DEPLOY.is_dir() else Path("/")),
                    )
                except subprocess.TimeoutExpired:
                    ok = False
                    output.append(f"délai dépassé ({timeout} s)")
                    break
                output.append(redact((done.stdout + done.stderr)[-OUTPUT_TAIL:]))
                if done.returncode != 0:
                    ok = False
                    report["exit_code"] = done.returncode
                    break
        details, message = {}, None
        if read:
            ok, details, message = read(params, ok)
        last = "\n".join(output).strip().splitlines()
        report.update(
            state="done" if ok else "failed",
            ok=ok,
            message=message
            or (("Fait" if ok else "Échec") + (f" : {last[-1][:200]}" if last else "")),
            result={"output": "\n".join(output)[-OUTPUT_TAIL:], **details},
        )
        if ok and name == AGENT_UPDATE:
            # Le compte rendu final viendra de la nouvelle version (ou du retour arrière)
            report.update(state="running", restart=True)
    except Refused as exc:
        report.update(state="refused", ok=False, message=str(exc), result={})
    report["finished_at"] = now_iso()
    journal_local(report)
    return report


def journal_local(report: dict) -> None:
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        with open(STATE / "journal.jsonl", "a") as handle:
            entry = {
                k: report.get(k)
                for k in ("name", "params", "state", "ok", "message", "finished_at")
            }
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


# --- Relevé de la machine ---


def _meminfo() -> dict:
    values = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, rest = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                values[key] = int(rest.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return {
        "total_bytes": values.get("MemTotal"),
        "available_bytes": values.get("MemAvailable"),
    }


def _uptime() -> float | None:
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None


def _containers() -> list[dict] | None:
    docker = os.environ.get("DOCKER", "docker")
    if shutil.which(docker) is None:
        return None
    try:
        done = subprocess.run(
            [docker, "ps", "-a", "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    out = []
    for line in done.stdout.splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        out.append(
            {
                "name": item.get("Names"),
                "image": item.get("Image"),
                "state": item.get("State"),
                "status": item.get("Status"),
                "project": (item.get("Labels") or "")
                .split("com.docker.compose.project=")[-1]
                .split(",")[0]
                if "com.docker.compose.project=" in (item.get("Labels") or "")
                else None,
            }
        )
    return out


# --- États de santé (0.1.1) : relevés avec le reste, coûteux donc gardés quelque temps ---


def _cached(name: str, seconds: int, compute):
    """Résultat de compute() gardé `seconds` dans STATE (certificats, journaux, mises à jour)."""
    path = STATE / f"etat-{name}.json"
    kept = _read_json(path)
    if isinstance(kept, dict) and time.time() - kept.get("at", 0) < seconds:
        return kept.get("value")
    value = compute()
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"at": time.time(), "value": value}))
    except OSError:
        pass
    return value


def verification_lines() -> list[str] | None:
    """Dernier contrôle complet de la machine (verifier.sh), ligne par ligne, sans le chemin."""
    data = _read_json(ROOT / "essai" / "exploitation" / "verification.json")
    lines = data.get("lines") if isinstance(data, dict) else None
    if not isinstance(lines, list):
        return None
    return [str(line)[:200] for line in lines[:80]]


def offsite_copy() -> dict | None:
    """Dernière copie hors de la machine : date, nombre d'archives, dernière erreur. Essai du
    VPS (envoyer-sauvegardes.sh) ou instance du kit (copy-backups.sh, 1.0.7) ;
    `configured` : le kit en règle une, et la console signale alors une copie manquante. Ni
    destination ni accès."""
    kit = kit_dir() if layout() == "kit" else None
    folder = kit_backup_dir(kit) if kit is not None else backup_dir("essai")
    configured = kit is not None and bool(env_value(kit / ".env", "SETLINE_COPIE"))
    data = _read_json(folder / "etat" / "copie.json")
    if not isinstance(data, dict):
        data = {} if configured else None
    if data is None:
        return None
    return {
        "date": str(data.get("date") or "")[:40] or None,
        "archives": data.get("archives"),
        "error": str(data.get("erreur") or "")[:200] or None,
        "configured": configured,
    }


def clock() -> dict:
    """Horloge synchronisée (NTP) : un décalage fait échouer les codes de double facteur."""
    synced = None
    if shutil.which("timedatectl"):
        try:
            done = subprocess.run(
                ["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                capture_output=True,
                text=True,
                timeout=10,
                stdin=subprocess.DEVNULL,
            )
            if done.stdout.strip() in ("yes", "no"):
                synced = done.stdout.strip() == "yes"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {"ntp": synced}


#: Paquets en attente remontés au plus (#300) : la console n'en montre pas davantage
UPGRADABLE_MAX = 100
#: Ligne de `apt list --upgradable` : « nom/suite1,suite2 version arch [upgradable from: …] »
UPGRADABLE = re.compile(r"^([a-z0-9][a-z0-9+.-]*)/(\S+) (\S+) (\S+)")


def upgradable_packages(text: str) -> list[dict]:
    """Paquets en attente lus dans la sortie de `apt list --upgradable` : nom, version proposée,
    et s'ils viennent d'une suite de sécurité."""
    out = []
    for line in text.splitlines():
        match = UPGRADABLE.match(line.strip())
        if match:
            name, suites, version, arch = match.groups()
            out.append(
                {
                    "name": name,
                    "version": version[:80],
                    "arch": arch[:20],
                    "security": "-security" in suites,
                }
            )
    return out[:UPGRADABLE_MAX]


def _today() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def date_pending(packages: list[dict]) -> list[dict]:
    """Ajoute à chaque paquet la date depuis laquelle l'agent le voit en attente, dans cette
    version (#300) : gardée dans STATE, oubliée dès qu'il ne l'est plus. Un agent qui vient
    d'arriver ne sait rien d'avant lui : la date est alors celle de son premier relevé."""
    path = STATE / "paquets-en-attente.json"
    kept = _read_json(path)
    kept = kept if isinstance(kept, dict) else {}
    moment, seen = _today(), {}
    for package in packages:
        key = f"{package['name']}:{package.get('arch', '')} {package['version']}"
        since = kept.get(key) if isinstance(kept.get(key), str) else moment
        seen[key] = package["since"] = since
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(seen))
    except OSError:
        pass
    return packages


def _reboot_since() -> str | None:
    """Date de la demande de redémarrage : celle du fichier que posent les paquets qui la font."""
    try:
        stamp = Path("/var/run/reboot-required").stat().st_mtime
    except OSError:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp))


def _system_updates() -> dict:
    """Mises à jour du système (#300) : nombres (apt-check), paquets en attente et depuis quand
    (apt list), demande de redémarrage et sa date. Sans aucun des deux programmes, `updates`
    reste None : la console le montre comme « non relevé », jamais comme zéro."""
    out: dict = {
        "reboot_required": Path("/var/run/reboot-required").exists(),
        "reboot_since": _reboot_since(),
        "updates": None,
    }
    check = Path("/usr/lib/update-notifier/apt-check")
    if check.is_file():
        try:
            done = subprocess.run(
                [str(check)],
                capture_output=True,
                text=True,
                timeout=120,
                stdin=subprocess.DEVNULL,
            )
            counts = done.stderr.strip().split(";")
            if len(counts) == 2 and all(c.isdigit() for c in counts):
                out["updates"], out["security_updates"] = int(counts[0]), int(counts[1])
        except (OSError, subprocess.TimeoutExpired):
            pass
    if shutil.which("apt"):
        try:
            done = subprocess.run(
                ["apt", "list", "--upgradable"],
                capture_output=True,
                text=True,
                timeout=120,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "LANG": "C", "LC_ALL": "C"},
            )
            if done.returncode == 0:
                packages = date_pending(upgradable_packages(done.stdout))
                out["packages"] = packages
                if out["updates"] is None:
                    out["updates"] = len(packages)
                    out["security_updates"] = sum(1 for p in packages if p["security"])
        except (OSError, subprocess.TimeoutExpired):
            pass
    return out


def system_updates() -> dict:
    return _cached("systeme", 6 * 3600, _system_updates)


def public_hosts() -> dict[str, str]:
    """Adresses publiques des instances de la machine : pile → nom d'hôte."""
    out = {}
    for pile in ("demo", "essai"):
        url = env_value(ROOT / pile / ".env", "SETLINE_PUBLIC_URL")
        if url.startswith("https://"):
            out[pile] = urllib.parse.urlsplit(url).hostname or ""
    console = env_value(ROOT / "console" / ".env", "CONSOLE_DOMAIN")
    if console:
        out["console"] = console
    kit = kit_dir()
    if kit is not None:
        url = env_value(kit / ".env", "SETLINE_PUBLIC_URL")
        if url.startswith("https://"):
            out[KIT_PILE] = urllib.parse.urlsplit(url).hostname or ""
    return {pile: host for pile, host in out.items() if host and not host.endswith("localhost")}


def _certificate_days(host: str) -> int | None:
    import ssl

    try:
        context = ssl.create_default_context()
        with (
            socket.create_connection((host, 443), timeout=5) as raw,
            context.wrap_socket(raw, server_hostname=host) as tls,
        ):
            cert = tls.getpeercert()
        return int((ssl.cert_time_to_seconds(cert["notAfter"]) - time.time()) // 86400)
    except (OSError, ValueError, KeyError):
        return None


def certificates() -> list[dict]:
    """Jours restants du certificat HTTPS de chaque adresse (None : invalide ou injoignable)."""
    return _cached(
        "certificats",
        6 * 3600,
        lambda: [
            {"pile": pile, "host": host, "days": _certificate_days(host)}
            for pile, host in sorted(public_hosts().items())
        ],
    )


#: Une réponse 5xx dans le journal du service web : format combiné (`HTTP/1.1" 502 157`) ou
#: format `setline` des instances depuis la 0.1.15 (`"GET /api/x" 502 157 rt=…`) ; et le repère
#: des courriels que l'API n'a pas pu remettre (app.auth.send_mail)
SERVER_ERROR = re.compile(r'" 5\d\d \d+ ')
#: Fournisseur d'IA d'une organisation muet ou en refus (1.0.6, E5) : 502 de l'assistant, compté
#: à part, jamais en erreur de Setlines
AI_UNAVAILABLE = re.compile(r'"[A-Z]+ /api/ai/[^" ]*(?: HTTP/[\d.]+)?" 502 \d+ ')
MAIL_FAILURE = "Courriel en échec"
#: Secret enregistré que la clé ne déchiffre plus (backend/app/core/crypto.py, #280)
UNREADABLE_SECRET = "Secret enregistré illisible"

#: Performances (0.1.16, #380) : un appel de l'API dans le format `setline` du serveur web
#: (frontend/nginx.conf, nginx-console.conf). Le chemin seul, jamais ce qui suit « ? ».
API_CALL = re.compile(
    r'"(?P<method>[A-Z]+) (?P<path>/api/\S*)" (?P<status>\d{3}) \d+ rt=(?P<rt>[\d.]+)'
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NUMBER = re.compile(r"/\d+(?=/|$)")
#: Un segment long (jeton d'un lien de kit, de connexion…) : jamais recopié dans un relevé
TOKEN = re.compile(r"/[A-Za-z0-9_-]{20,}(?=/|$)")
#: Seuil T de l'Apdex (ms) : satisfaisant ≤ T, tolérable ≤ 4 T, frustrant au-delà ou en 5xx
APDEX_T = 500
#: Bornes (ms) de l'histogramme des temps ; la dernière case compte tout ce qui dépasse
PERF_EDGES = (100, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 5000, 10000)
#: Routes gardées par relevé : les plus coûteuses en temps cumulé
PERF_ROUTES = 15
#: Au plus une heure de journal relue après un silence de l'agent
PERF_MAX_GAP = 3600


def perf_block(lines) -> dict | None:
    """Agrégats d'un morceau de journal : compteurs, histogramme, routes (sans identifiants).

    Additifs : la console somme les relevés d'une période, puis en tire Apdex, médiane, p95 et
    taux d'erreur. Rien d'autre que la méthode et le chemin, identifiants remplacés par {id}."""
    calls = satisfied = tolerating = errors = ai_unavailable = 0
    hist = [0] * (len(PERF_EDGES) + 1)
    routes: dict[str, list] = {}
    for line in lines:
        m = API_CALL.search(line)
        if m is None or m["path"] == "/api/health":
            continue
        ms = float(m["rt"]) * 1000
        status = int(m["status"])
        if status == 502 and m["path"].startswith("/api/ai/"):
            # Refus du fournisseur d'IA (E5) : ni appel de Setlines, ni erreur, ni Apdex
            ai_unavailable += 1
            continue
        calls += 1
        if status >= 500:
            errors += 1
        elif ms <= APDEX_T:
            satisfied += 1
        elif ms <= 4 * APDEX_T:
            tolerating += 1
        hist[next((i for i, edge in enumerate(PERF_EDGES) if ms <= edge), len(PERF_EDGES))] += 1
        path = TOKEN.sub("/{jeton}", UUID.sub("{id}", m["path"]))
        route = f"{m['method']} {NUMBER.sub('/{id}', path)}"
        r = routes.setdefault(route, [0, 0.0, 0.0, 0])
        r[0] += 1
        r[1] += ms
        r[2] = max(r[2], ms)
        r[3] += status >= 500
    if not calls and not ai_unavailable:
        return None
    top = sorted(routes.items(), key=lambda kv: kv[1][1], reverse=True)[:PERF_ROUTES]
    return {
        "calls": calls,
        "satisfied": satisfied,
        "tolerating": tolerating,
        "errors": errors,
        "ai_unavailable": ai_unavailable,
        "hist": hist,
        "routes": {k: [v[0], round(v[1]), round(v[2]), v[3]] for k, v in top},
    }


def performances() -> dict | None:
    """Temps de réponse de l'API de chaque instance depuis le relevé précédent (0.1.16, #380).

    Chaque relevé couvre l'intervalle qui suit le précédent, sans chevauchement : la console
    peut les additionner. Le repère de fin est gardé dans STATE ; après un long silence, une
    heure au plus est relue."""
    docker = os.environ.get("DOCKER", "docker")
    marker = STATE / "etat-performances.json"
    until = int(time.time())
    kept = _read_json(marker)
    since = kept.get("until") if isinstance(kept, dict) else None
    if not isinstance(since, int) or since >= until or until - since > PERF_MAX_GAP:
        since = until - INTERVAL
    piles: dict = {}
    for item in _containers() or []:
        name, pile = item.get("name") or "", _pile_of(item.get("project"))
        if pile is None or not name.endswith("-web-1") or item.get("state") != "running":
            continue
        try:
            done = subprocess.run(
                [docker, "logs", "--since", str(since), "--until", str(until), name],
                capture_output=True,
                text=True,
                timeout=60,
                stdin=subprocess.DEVNULL,
                errors="replace",
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        block = perf_block(done.stdout.splitlines())
        if block:
            piles[pile] = block
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"until": until}))
    except OSError:
        pass
    stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))  # noqa: E731
    return {"since": stamp(since), "until": stamp(until), "apdex_t": APDEX_T, "piles": piles}


def _pile_of(project: str | None) -> str | None:
    if not project:
        return None
    if project.startswith("setline-") and project[8:] in PILES:
        return project[8:]
    return KIT_PILE if layout() == "kit" else None


def _stream_lines(args: list[str], timeout: float, state: dict):
    """Lignes de sortie et d'erreur d'une commande, lues au fil de l'eau (audit 1.0.5) : 24 h de
    journal d'une instance chargée pèsent près de 100 Mo, et les garder d'un bloc coûtait 431 Mo
    à l'agent. La commande est arrêtée passé `timeout` secondes, même si elle n'écrit plus rien ;
    `state["complete"]` n'est vrai que si la lecture est allée au bout dans le temps imparti."""
    state["complete"] = False
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            errors="replace",
        )
    except OSError:
        return
    timer = threading.Timer(timeout, proc.kill)
    timer.daemon = True
    timer.start()
    try:
        yield from proc.stdout
        state["complete"] = timer.is_alive()
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()


def _count_logs() -> dict:
    out: dict = {}
    docker = os.environ.get("DOCKER", "docker")
    for item in _containers() or []:
        name, pile = item.get("name") or "", _pile_of(item.get("project"))
        service = "web" if name.endswith("-web-1") else "api" if name.endswith("-api-1") else None
        if pile is None or service is None or item.get("state") != "running":
            continue
        errors = mails = secrets = ai_down = 0
        state: dict = {}
        for line in _stream_lines([docker, "logs", "--since", "24h", name], 60, state):
            if service == "web":
                down = len(AI_UNAVAILABLE.findall(line))
                errors += len(SERVER_ERROR.findall(line)) - down
                ai_down += down
            else:
                mails += line.count(MAIL_FAILURE)
                secrets += line.count(UNREADABLE_SECRET)
        if not state["complete"]:
            continue  # lecture impossible ou coupée : pas de compte partiel présenté comme sûr
        counts = out.setdefault(pile, {})
        if service == "web":
            counts["errors_5xx"] = errors
            counts["ai_unavailable"] = ai_down
        else:
            counts["mail_failures"] = mails
            counts["unreadable_secrets"] = secrets
    return out


def log_counts() -> dict:
    """Par instance, sur 24 h : réponses en erreur serveur, courriels en échec, secrets
    illisibles."""
    return _cached("journaux", 3600, _count_logs)


def health() -> dict:
    """États de santé de la machine et de ses instances, aucun secret ni contenu."""
    return {
        "verification": verification_lines(),
        "offsite": offsite_copy(),
        "clock": clock(),
        "system": system_updates(),
        "certificates": certificates(),
        "logs": log_counts(),
    }


def reading() -> dict:
    """Ce que la machine dit d'elle : agrégats seulement, jamais un contenu ni un secret."""
    target = ROOT if ROOT.is_dir() else Path("/")
    disk = shutil.disk_usage(target)
    try:
        load = list(os.getloadavg())
    except OSError:
        load = None
    piles = [p for p in PILES if (ROOT / p / ".env").is_file()]
    if layout() == "kit":
        piles.append(KIT_PILE)
    control = _read_json(ROOT / "essai" / "exploitation" / "controle.json")
    return {
        "date": now_iso(),
        "hostname": socket.gethostname(),
        "agent_version": VERSION,
        "layout": layout(),
        "uptime_s": _uptime(),
        "load": load,
        "memory": _meminfo(),
        "disk": {
            "path": str(target),
            "total_bytes": disk.total,
            "used_bytes": disk.used,
        },
        "piles": piles,
        # Version de l'instance du kit (0.2.3) : la console propose les kits plus récents
        **({"kit_version": kit_version()} if layout() == "kit" else {}),
        # Édition et adresse de l'instance du kit (1.0.3) : la console remet son kit Pro à une
        # instance Pro, sous une licence établie pour cette adresse
        **(kit_identity() if layout() == "kit" else {}),
        "containers": _containers(),
        # Dernier contrôle des instances (exploitation.sh) : versions, schémas, santé
        "instances": (control or {}).get("instances"),
        "control_date": (control or {}).get("date"),
        "catalogue": catalogue(),
        # Archives restaurables depuis la console (0.1.1) : noms et tailles, jamais le contenu
        "archives": archives(),
        # Connexion de gestion de chaque instance (portées, agrégats) ; jamais le jeton
        "management": management_reading(),
        # États de santé (0.1.1) : contrôle complet, copie hors machine, horloge, système,
        # certificats, erreurs et courriels en échec sur 24 h
        "health": health(),
        # Temps de réponse de chaque instance depuis le relevé précédent (0.1.16) : agrégats
        "performances": performances(),
    }


# --- Connexion de gestion (lot CD) : l'agent interroge chaque instance de la machine ---

#: Ce que l'agent lit pour chaque portée accordée (GET), jamais plus ; les compteurs de visites
#: (lot CF) ne se lisent que sur la démonstration
MANAGEMENT_READS = {
    "observer": ["status"],
    "alerter": ["alerts"],
    "assister": ["activity", "demo-visits", "feedback"],
}
ONLY_ON = {"demo-visits": ("demo",)}
MANAGEMENT_PILES = ("demo", "essai")
#: Demandes d'instance que la console peut remettre à une instance (lot CF) : liste fermée
INSTANCE_REQUESTS = (
    ("PUT", re.compile(r"^demo-state$")),
    ("POST", re.compile(r"^notice$")),
    ("DELETE", re.compile(r"^notice/[0-9a-f-]{36}$")),
    ("POST", re.compile(r"^trials$")),
)


def env_value(path: Path, key: str) -> str:
    """Valeur d'une ligne KEY=valeur d'un fichier .env, sans l'interpréter."""
    try:
        for line in path.read_text().splitlines():
            if line.startswith(key + "="):
                return env_unquote(line[len(key) + 1 :])
    except OSError:
        pass
    return ""


def management_targets() -> dict[str, tuple[str, str]]:
    """Instances de la machine qui ont un jeton de gestion : pile → (adresse, jeton)."""
    out = {}
    for pile in MANAGEMENT_PILES:
        env = ROOT / pile / ".env"
        token = env_value(env, "SETLINE_MANAGEMENT_TOKEN")
        url = env_value(env, "SETLINE_PUBLIC_URL").rstrip("/")
        if len(token) >= 32 and url.startswith(("https://", "http://localhost", "http://127.")):
            out[pile] = (url, token)
    kit = kit_dir() if not out else None
    if kit is not None:
        token = env_value(kit / ".env", "SETLINE_MANAGEMENT_TOKEN")
        if len(token) >= 32:
            out[KIT_PILE] = (kit_local_url(kit), token)
    return out


def kit_identity() -> dict:
    kit = kit_dir()
    if kit is None:
        return {}
    edition = manifest_field(kit / "MANIFESTE", "edition") or "socle"
    url = env_value(kit / ".env", "SETLINE_PUBLIC_URL")
    host = (urllib.parse.urlsplit(url).hostname or "") if "://" in url else ""
    return {"kit_edition": edition if edition in ("socle", "pro") else "socle", "kit_host": host}


def kit_version() -> str | None:
    kit = kit_dir()
    version = env_value(kit / ".env", "SETLINE_VERSION") if kit else ""
    return version if VERSION_RE.fullmatch(version) else None


def kit_local_url(kit: Path) -> str:
    """A21 (B10) : l'agent joint l'instance du kit sur la machine même, par le port du service
    web (SETLINE_PORT), quel que soit le mode (essai en HTTP, certificat interne, Let's Encrypt) :
    le jeton ne quitte pas la machine et aucun certificat n'est à vérifier. Une adresse d'écoute
    précise (SETLINE_BIND=192.168.1.10) remplace 127.0.0.1 ; 0.0.0.0 ou vide : 127.0.0.1."""
    env = kit / ".env"
    port = env_value(env, "SETLINE_PORT") or "8080"
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        port = "8080"
    bind = env_value(env, "SETLINE_BIND")
    host = "127.0.0.1"
    if bind and bind not in ("0.0.0.0", "::", "[::]") and re.fullmatch(r"[0-9.]{7,15}", bind):
        host = bind
    return f"http://{host}:{port}"


def is_loopback_name(host: str) -> bool:
    """« localhost » et ses sous-domaines (`setlines.localhost`) : la machine elle-même (RFC 6761).
    glibc ne résout pas toujours les sous-domaines sans ligne dans /etc/hosts (WSL, Debian)."""
    host = (host or "").lower().rstrip(".")
    return host == "localhost" or host.endswith(".localhost")


class _LoopbackHTTPS(http.client.HTTPSConnection):
    """HTTPS vers 127.0.0.1 sous le nom de l'instance (SNI et Host gardés). Le certificat est
    celui que Caddy émet en local (`tls internal`), d'une autorité que la machine ne connaît pas :
    il n'est pas vérifié, ce qui ne pèse rien sur la boucle locale, qui ne quitte pas la machine."""

    def connect(self) -> None:
        raw = socket.create_connection(("127.0.0.1", self.port or 443), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def http_request(
    url: str, method: str, body: bytes | None, headers: dict, timeout: int
) -> tuple[int, str]:
    """Une requête HTTP(S) : (statut, texte). Une adresse en .localhost passe par 127.0.0.1."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" and is_loopback_name(parts.hostname or ""):
        import ssl

        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        conn = _LoopbackHTTPS(parts.hostname, parts.port or 443, timeout=timeout, context=context)
        try:
            target = parts.path + (f"?{parts.query}" if parts.query else "")
            conn.request(method, target, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, response.read().decode()
        finally:
            conn.close()
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, ""


def management_call(url: str, token: str, method: str, path: str, payload: dict | None = None):
    body = json.dumps(payload).encode() if payload is not None else None
    headers = {
        "Authorization": f"Management {token}",
        "User-Agent": f"setline-agent/{VERSION}",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    try:
        code, text = http_request(url + "/api/management/" + path, method, body, headers, 15)
        if code >= 400:
            raise ConsoleError(code, f"instance : HTTP {code}")
        return json.loads(text) if text else {}
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        raise ConsoleError(None, f"instance injoignable : {exc}") from exc


def management_reading(targets: dict | None = None) -> dict:
    """Pour chaque instance : portées accordées, puis les agrégats de ces portées seulement."""
    out = {}
    for pile, (url, token) in (management_targets() if targets is None else targets).items():
        item: dict = {"at": now_iso()}
        try:
            item["connection"] = management_call(url, token, "GET", "connection")
            for scope, paths in MANAGEMENT_READS.items():
                if scope not in (item["connection"].get("scopes") or []):
                    continue
                for path in paths:
                    if path in ONLY_ON and pile not in ONLY_ON[path]:
                        continue
                    try:
                        item[path] = management_call(url, token, "GET", path)
                    except ConsoleError as exc:
                        item.setdefault("errors", []).append(f"{path} : {exc}")
        except ConsoleError as exc:
            item["error"] = str(exc)[:200]
        out[pile] = item
    return out


def relay_scope_requests(requests: list, targets: dict | None = None) -> None:
    """Remet à chaque instance les portées demandées en console ; l'administrateur décide."""
    targets = management_targets() if targets is None else targets
    for item in requests or []:
        pile = item.get("pile") if isinstance(item, dict) else None
        if pile not in targets:
            log(f"demande de portée pour {pile!r} : instance sans jeton de gestion")
            continue
        url, token = targets[pile]
        body = {"scope": item.get("scope"), "note": item.get("note")}
        try:
            management_call(url, token, "POST", "requests", body)
            log(f"portée {item.get('scope')} demandée à {pile}")
        except ConsoleError as exc:
            log(f"demande de portée à {pile} non remise : {exc}")


def relay_instance_requests(requests: list, targets: dict | None = None) -> list[dict]:
    """Remet à chaque instance les demandes de la console (état de la démonstration, bandeau) :
    liste fermée de chemins, un compte rendu par demande. L'instance vérifie la portée."""
    targets = management_targets() if targets is None else targets
    out = []
    for item in requests or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        report = {"id": item["id"], "ok": False, "status": None, "message": ""}
        pile, method, path = (
            item.get("pile"),
            str(item.get("method", "")),
            str(item.get("path", "")),
        )
        allowed = any(m == method and rx.fullmatch(path) for m, rx in INSTANCE_REQUESTS)
        if not allowed:
            report["message"] = f"demande refusée par l'agent : {method} {path}"[:300]
        elif pile not in targets:
            report["message"] = f"instance {pile!r} sans jeton de gestion"
        else:
            url, token = targets[pile]
            try:
                body = item.get("body") if isinstance(item.get("body"), dict) else None
                result = management_call(url, token, method, path, body)
                report.update(
                    ok=True,
                    status=200,
                    result=result if isinstance(result, dict) else {},
                )
            except ConsoleError as exc:
                report.update(status=exc.status, message=str(exc)[:300])
        outcome = "ok" if report["ok"] else report["message"]
        log(f"demande {item.get('kind') or path} pour {pile} : {outcome}")
        out.append(report)
    return out


def pending_instance_results() -> list[dict]:
    path = STATE / "demandes-a-envoyer.jsonl"
    try:
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    except (OSError, ValueError):
        return []


def keep_instance_results(results: list[dict]) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "demandes-a-envoyer.jsonl"
    if not results:
        path.unlink(missing_ok=True)
        return
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results[-100:]))


# --- Échanges avec la console ---


def load_config() -> dict | None:
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return None


def save_config(config: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG.parent, 0o700)
    tmp = CONFIG.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(config, handle, indent=2)
    tmp.replace(CONFIG)


def check_console_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise SystemExit("Adresse de la console : https:// obligatoire")
    return f"{parts.scheme}://{parts.netloc}"


def sign(key: bytes, method: str, path: str, stamp: int, body: bytes) -> str:
    message = f"{method}\n{path}\n{stamp}\n{hashlib.sha256(body).hexdigest()}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


class ConsoleError(Exception):
    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status


_last_stamp = 0


def stamp_ms() -> int:
    """Heure en millisecondes, strictement croissante dans ce processus."""
    global _last_stamp
    value = max(int(time.time() * 1000), _last_stamp + 1)
    _last_stamp = value
    return value


PROXY_RE = re.compile(r"^https?://[^\s/@]+(@[^\s/@]+)?(:\d{1,5})?/?$")
#: Écart d'horloge au-delà duquel la console refuse les requêtes (agents.CLOCK_SKEW_MS)
CLOCK_LIMIT = 300


def opener(config: dict | None):
    """Proxy d'entreprise (A15, G7) : celui donné à l'enrôlement, gardé dans la configuration,
    puisque sudo et systemd ne transmettent pas HTTPS_PROXY ; sinon celui de l'environnement."""
    proxy = (config or {}).get("proxy")
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else []
    return urllib.request.build_opener(*handlers)


def signed_headers(config: dict | None, method: str, path: str, body: bytes) -> dict:
    headers = {"User-Agent": f"setline-agent/{VERSION}"}
    if config is not None and config.get("key"):
        stamp = stamp_ms()
        key = bytes.fromhex(config["key"])
        headers["Authorization"] = f"Agent {config['machine_id']}"
        headers["X-Setline-Time"] = str(stamp)
        headers["X-Setline-Signature"] = sign(key, method, path, stamp, body)
    return headers


def clock_hint(headers) -> str:
    """Refus de la console : si son heure (en-tête Date) s'écarte de celle de la machine de
    plus de 4 min, c'est l'horloge, à dire en clair (A15, G7)."""
    import email.utils

    try:
        theirs = email.utils.parsedate_to_datetime(headers.get("Date")).timestamp()
    except (TypeError, ValueError, AttributeError):
        return ""
    gap = time.time() - theirs
    if abs(gap) < CLOCK_LIMIT - 60:
        return ""
    way = "en avance" if gap > 0 else "en retard"
    return (
        f" ; horloge de la machine {way} de {abs(gap) / 60:.0f} min sur la console, qui refuse"
        f" au-delà de {CLOCK_LIMIT // 60} min : timedatectl set-ntp true"
    )


def unreachable(exc: BaseException, config: dict | None) -> str:
    """Console injoignable : la cause probable, proxy ou certificat (A15, G7)."""
    reason = getattr(exc, "reason", exc)
    text = str(reason)[:160]
    if "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text:
        return (
            f"certificat de la console refusé ({text}) : un proxy qui inspecte le HTTPS ?"
            " Demander une exception pour l'adresse de la console"
        )
    via = (config or {}).get("proxy") or os.environ.get("HTTPS_PROXY") or ""
    hint = (
        f" ; proxy utilisé : {redact_proxy(via)}"
        if via
        else " ; derrière un proxy d'entreprise : enrôler avec --proxy http://proxy:port"
    )
    return f"console injoignable ({text}){hint}"


def redact_proxy(proxy: str) -> str:
    return re.sub(r"//[^/@]+@", "//***@", proxy or "")


def call(
    config: dict | None,
    method: str,
    path: str,
    payload: dict,
    console: str | None = None,
):
    body = json.dumps(payload, ensure_ascii=False).encode()
    base = console or config["console"]
    headers = {"Content-Type": "application/json", **signed_headers(config, method, path, body)}
    request = urllib.request.Request(base + path, data=body, method=method, headers=headers)
    try:
        with opener(config).open(request, timeout=30) as response:
            text = response.read().decode()
            return json.loads(text) if text else {}
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode()).get("detail")
        except (ValueError, AttributeError):
            detail = None
        hint = clock_hint(exc.headers) if exc.code == 401 else ""
        raise ConsoleError(exc.code, str(detail or exc.reason) + hint) from exc
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        raise ConsoleError(None, unreachable(exc, config)) from exc


def fetch(config: dict, path: str, dest: Path) -> int:
    """GET signé d'un gros fichier, écrit dans `dest` ; reprend où il s'était arrêté (Range).
    Rend la taille obtenue ; ConsoleError si l'échange s'interrompt (la partie reçue reste)."""
    have = dest.stat().st_size if dest.is_file() else 0
    headers = signed_headers(config, "GET", path, b"")
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(config["console"] + path, method="GET", headers=headers)
    try:
        with opener(config).open(request, timeout=60) as response:
            mode = "ab" if have and response.status == 206 else "wb"
            announced = response.headers.get("Content-Length")
            got = 0
            with open(dest, mode) as handle:
                os.chmod(dest, 0o600)
                for block in iter(lambda: response.read(1 << 20), b""):
                    handle.write(block)
                    got += len(block)
            # Connexion coupée en route : read() rend b"" sans erreur, la longueur le dit
            if announced and announced.isdigit() and got < int(announced):
                raise ConsoleError(None, f"envoi interrompu après {got} octets")
    except urllib.error.HTTPError as exc:
        if exc.code == 416:
            return have
        hint = clock_hint(exc.headers) if exc.code == 401 else ""
        raise ConsoleError(exc.code, f"HTTP {exc.code}{hint}") from exc
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        raise ConsoleError(None, unreachable(exc, config)) from exc
    return dest.stat().st_size


def buffer_reading(data: dict) -> None:
    """Mode dégradé : le relevé est gardé localement (24 h glissantes)."""
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "releves.jsonl"
    limit = time.time() - BUFFER_SECONDS
    kept = []
    try:
        for line in path.read_text().splitlines():
            try:
                if json.loads(line).get("_at", 0) >= limit:
                    kept.append(line)
            except ValueError:
                continue
    except OSError:
        pass
    kept.append(json.dumps({**data, "_at": time.time()}, ensure_ascii=False))
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(kept) + "\n")
    tmp.replace(path)


def pending_results() -> list[dict]:
    path = STATE / "a-envoyer.jsonl"
    try:
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    except (OSError, ValueError):
        return []


def keep_results(results: list[dict]) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "a-envoyer.jsonl"
    if not results:
        path.unlink(missing_ok=True)
        return
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results[-50:]))


def note_contact(ok: bool, message: str = "") -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    state = _read_json(STATE / "contact.json") or {}
    if ok:
        state["last_ok"] = now_iso()
    else:
        state["last_error"] = now_iso()
        state["error"] = message[:300]
    (STATE / "contact.json").write_text(json.dumps(state))


def exchange(config: dict) -> int:
    """Un échange : relevé (avec les comptes rendus en attente), puis les actions reçues.
    Rend le délai avant le prochain échange, en secondes."""
    data = reading()
    results = pending_results()
    payload = {"reading": data, "results": results}
    instance_results = pending_instance_results()
    if instance_results:
        payload["instance_results"] = instance_results
    try:
        answer = call(config, "POST", "/api/agents/readings", payload)
    except ConsoleError as exc:
        buffer_reading(data)
        note_contact(False, str(exc))
        log(f"relevé gardé localement ({exc})")
        if exc.status == 401:
            # Clé révoquée ou machine retirée : la machine continue sans console
            return 600
        return INTERVAL
    note_contact(True)
    keep_results([])
    keep_instance_results([])
    trial_confirm(config)
    relay_scope_requests(answer.get("scope_requests") or [])
    reports = relay_instance_requests(answer.get("instance_requests") or [])
    if reports:
        try:
            call(config, "POST", "/api/agents/instance-results", {"results": reports})
        except ConsoleError:
            keep_instance_results(reports)
    for action in answer.get("actions", []):
        action_id = action.get("id")
        try:
            call(config, "POST", f"/api/agents/actions/{action_id}", {"state": "running"})
        except ConsoleError:
            pass
        report = run_action(
            action.get("name", ""),
            action.get("params") or {},
            action.get("sha256"),
            from_console=True,
        )
        report["id"] = action_id
        if report.pop("restart", False):
            note_trial_action(action_id)
        try:
            call(config, "POST", f"/api/agents/actions/{action_id}", report)
        except ConsoleError:
            if report["state"] != "running":
                keep_results(pending_results() + [report])
        if RESTART:
            # Remplacé : plus rien ne se lance avec l'ancienne version
            break
    return int(answer.get("next", INTERVAL))


# --- Ligne de commande ---


def cmd_enrol(args) -> int:
    console = check_console_url(args.console)
    kit = None
    if getattr(args, "kit", None):
        kit = Path(args.kit).resolve()
        if not is_kit(kit):
            print(
                f"{kit} n'est pas un kit installé (docker-compose.yml, .env, MANIFESTE)",
                file=sys.stderr,
            )
            return 1
        os.environ["SETLINE_KIT_DIR"] = str(kit)
    # A15 : sudo et systemd perdent HTTPS_PROXY ; --proxy (ou celui du shell) est gardé
    proxy = (
        getattr(args, "proxy", None)
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or ""
    ).strip()
    if proxy.lower() in ("aucun", "none"):
        proxy = ""
    if proxy and not PROXY_RE.fullmatch(proxy):
        print("Proxy attendu de la forme http://proxy.exemple.fr:3128", file=sys.stderr)
        return 1
    payload = {
        "code": args.code,
        # Sans --nom, la console garde le nom choisi pour le code d'enrôlement
        "name": args.nom or "",
        "hostname": socket.gethostname(),
        "agent_version": VERSION,
        "layout": layout(),
        "catalogue": catalogue(),
    }
    try:
        answer = call(
            {"proxy": proxy} if proxy else None,
            "POST",
            "/api/agents/enrol",
            payload,
            console=console,
        )
    except ConsoleError as exc:
        print(f"Enrôlement refusé : {exc}", file=sys.stderr)
        return 1
    save_config(
        {
            "console": console,
            "machine_id": answer["machine_id"],
            "key": answer["key"],
            "name": answer.get("name", payload["name"]),
            "enrolled_at": now_iso(),
            **({"kit": str(kit)} if kit else {}),
            **({"proxy": proxy} if proxy else {}),
        }
    )
    print(f"Machine enrôlée : {answer.get('name', payload['name'])} ({console})")
    install_service()
    return 0


def service_unit() -> str:
    """Le service systemd, au chemin réel de l'agent (deploy/ du VPS, kit, /opt/setline-agent)."""
    unit = Path(__file__).resolve().parent / "setline-agent.service"
    me = Path(__file__).resolve()
    lines = []
    for line in unit.read_text().splitlines():
        if line.startswith("ExecStart="):
            line = f"ExecStart=/usr/bin/python3 {me} service"
        elif line.startswith("Environment=SETLINE_ROOT="):
            line = f"Environment=SETLINE_ROOT={ROOT}"
        lines.append(line)
    return "\n".join(lines) + "\n"


def install_service() -> None:
    """Installe et démarre le service si la machine a systemd (sinon : à la main)."""
    if os.environ.get("SETLINE_SANS_SYSTEMD") == "1" or not Path("/run/systemd/system").is_dir():
        print("Sans systemd ici : lancer « setline-agent service » par le moyen de la machine")
        return
    Path("/etc/systemd/system/setline-agent.service").write_text(service_unit())
    for command in (
        ["systemctl", "daemon-reload"],
        ["systemctl", "enable", "--now", "setline-agent"],
    ):
        subprocess.run(command, check=False, stdin=subprocess.DEVNULL)
    print("Service setline-agent installé et démarré (systemctl status setline-agent)")


def cmd_service(_args) -> int:
    config = load_config()
    if config is None:
        print(
            f"Agent non enrôlé ({CONFIG} absent) : setline-agent enroler <code> --console …",
            file=sys.stderr,
        )
        return 1
    log(f"service démarré (agent {VERSION}), console {config['console']}")
    if not trial_start():
        return 0
    while True:
        try:
            delay = exchange(config)
        except Exception as exc:  # noqa: BLE001 - le service ne s'arrête jamais sur une erreur
            log(f"erreur inattendue : {exc}")
            delay = INTERVAL
        if RESTART:
            # systemd relance le service (Restart=always) : la nouvelle version prend la main
            log("agent remplacé : redémarrage du service")
            return 0
        if not trial_check():
            return 0
        # En essai, le délai de retour arrière se vérifie à temps
        limit = 900 if read_trial() is None else 120
        time.sleep(max(10, min(delay, limit)))


def cmd_once(_args) -> int:
    config = load_config()
    if config is None:
        print("Agent non enrôlé", file=sys.stderr)
        return 1
    exchange(config)
    return 0


def cmd_status(_args) -> int:
    config = load_config() or {}
    contact = _read_json(STATE / "contact.json") or {}
    try:
        kept = len((STATE / "releves.jsonl").read_text().splitlines())
    except OSError:
        kept = 0
    print(
        json.dumps(
            {
                "agent_version": VERSION,
                "enrolled": bool(config),
                "console": config.get("console"),
                "name": config.get("name"),
                "proxy": redact_proxy(config.get("proxy", "")) or None,
                "layout": layout(),
                "last_contact": contact.get("last_ok"),
                "last_error": contact.get("last_error"),
                "error": contact.get("error"),
                "buffered_readings": kept,
                "pending_results": len(pending_results()),
                "agent_trial": read_trial(),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_actions(_args) -> int:
    print(json.dumps(catalogue(), indent=2))
    return 0


def cmd_reading(_args) -> int:
    print(json.dumps(reading(), ensure_ascii=False, indent=2))
    return 0


def cmd_smtp(_args) -> int:
    """Mot de passe SMTP d'une instance du kit, saisi sur la machine (jamais par la console),
    puis démarrage de l'instance."""
    import getpass

    kit = kit_dir()
    if kit is None:
        print("Aucune instance du kit sur cette machine", file=sys.stderr)
        return 1
    if not env_value(kit / ".env", "SETLINE_SMTP_HOST"):
        print(f"Renseignez d'abord SETLINE_SMTP_HOST dans {kit / '.env'}", file=sys.stderr)
        return 1
    password = (
        getpass.getpass("Mot de passe SMTP : ") if sys.stdin.isatty() else sys.stdin.readline()
    )
    # Espaces au début ou à la fin gardés : seule la fin de ligne est retirée (A15, G3)
    password = password.rstrip("\r\n")
    if not password or not SECRET_RE.fullmatch(password):
        print("Mot de passe vide, ou avec un caractère de contrôle", file=sys.stderr)
        return 1
    env_path = kit / ".env"
    text = set_env(
        env_path.read_text(),
        {"SETLINE_SMTP_PASSWORD": env_quote(password), "SETLINE_LINKS_IN_LOG": "false"},
    )
    write_env(env_path, text)
    done = subprocess.run(compose(kit, "up", "-d"), stdin=subprocess.DEVNULL, check=False)
    print(
        "Instance démarrée"
        if done.returncode == 0
        else "Démarrage en échec : docker compose logs api"
    )
    return done.returncode


def cmd_version(_args) -> int:
    print(VERSION)
    return 0


def cmd_trial_check(_args) -> int:
    """Lancée par systemd-run avec la version précédente, 11 min après une mise à jour : si la
    nouvelle n'a toujours pas joint la console, elle est remplacée par la précédente."""
    trial = read_trial()
    if trial is None or time.time() - float(trial.get("since") or 0) < TRIAL_SECONDS:
        return 0
    if rollback(trial, "aucun contact avec la console après la mise à jour"):
        restart_service()
    return 0


def restart_service() -> None:
    if os.environ.get("SETLINE_SANS_SYSTEMD") == "1" or not Path("/run/systemd/system").is_dir():
        print("Relancer l'agent par le moyen de la machine (sans systemd ici)")
        return
    subprocess.run(["systemctl", "restart", "setline-agent"], check=False, stdin=subprocess.DEVNULL)


def local(name: str, params: dict) -> int:
    report = run_action(name, params)
    report["local"] = True
    # Le compte rendu part au prochain relevé : la console sait ce qui s'est fait à la main
    if load_config() is not None and report.pop("restart", None) is None:
        keep_results(pending_results() + [report])
    if RESTART:
        # Mise à jour de l'agent faite à la main : le service reprend avec la nouvelle version
        restart_service()
    print(
        json.dumps(
            {k: report.get(k) for k in ("name", "state", "ok", "message")},
            ensure_ascii=False,
        )
    )
    return 0 if report.get("ok") else 3 if report.get("state") == "refused" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="setline-agent", description="Agent de la Console Setlines"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    enrol = sub.add_parser("enroler", help="relie la machine à la console")
    enrol.add_argument("code")
    enrol.add_argument("--console", required=True)
    enrol.add_argument("--nom")
    enrol.add_argument("--kit", help="dossier du kit installé, s'il ne contient pas l'agent")
    enrol.add_argument("--proxy", help="proxy d'entreprise vers la console, http://hôte:port")
    sub.add_parser("service")
    sub.add_parser("une-fois")
    sub.add_parser("statut")
    sub.add_parser("actions")
    sub.add_parser("relever")
    sub.add_parser("smtp")
    sub.add_parser("controle")
    backup = sub.add_parser("sauvegarde")
    backup.add_argument("pile", nargs="?")
    antivirus = sub.add_parser("antivirus")
    antivirus.add_argument("etat")
    restart = sub.add_parser("redemarrer")
    restart.add_argument("pile")
    sub.add_parser("remise-demo")
    update = sub.add_parser("mise-a-jour")
    update.add_argument("version")
    agent_update = sub.add_parser(AGENT_UPDATE, help="agent servi par la console (#243)")
    agent_update.add_argument("version")
    kit_update = sub.add_parser(KIT_UPDATE, help="met à jour l'instance avec le zip du kit")
    kit_update.add_argument("zip")
    kit_update.add_argument(
        "--kit", help="dossier de l'instance (par défaut : celui de l'agent, ou le dossier courant)"
    )
    sub.add_parser("version")
    sub.add_parser("verifier-essai")
    args = parser.parse_args(argv)

    simple = {
        "enroler": cmd_enrol,
        "service": cmd_service,
        "une-fois": cmd_once,
        "statut": cmd_status,
        "actions": cmd_actions,
        "relever": cmd_reading,
        "smtp": cmd_smtp,
        "version": cmd_version,
        "verifier-essai": cmd_trial_check,
    }
    if args.command in simple:
        return simple[args.command](args)
    if args.command == KIT_UPDATE:
        # Agent lancé depuis le zip de la nouvelle version (instance 0.2.2 dans un dossier
        # quelconque) : le dossier donné, sinon le dossier courant s'il est celui d'une instance
        chosen = Path(args.kit).resolve() if args.kit else None
        if chosen is None and kit_dir() is None and is_kit(Path.cwd()):
            chosen = Path.cwd()
        if chosen is not None:
            if not is_kit(chosen):
                print(f"Pas d'instance du kit dans {chosen}", file=sys.stderr)
                return 1
            os.environ["SETLINE_KIT_DIR"] = str(chosen)
    params = {
        "sauvegarde": lambda: {"pile": args.pile or (KIT_PILE if layout() == "kit" else "essai")},
        "antivirus": lambda: {"etat": args.etat},
        "redemarrer": lambda: {"pile": args.pile},
        "mise-a-jour": lambda: {"version": args.version},
        AGENT_UPDATE: lambda: {"version": args.version},
        KIT_UPDATE: lambda: {"fichier": str(Path(args.zip).resolve())},
    }.get(args.command, dict)()
    return local(args.command, params)


if __name__ == "__main__":
    sys.exit(main())
