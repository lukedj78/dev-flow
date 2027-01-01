"""The ready-made blocks of the project's component library, set beside the screens that are about to be drawn.

Used by `wireframes.py blocks` and `wireframes.py area`. On a real project (2026-12-31) the 404, 500, 403 and offline pages were
composed by hand although the library had a block for exactly those, and the user was the one who noticed. Stdlib only.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CACHE = ".workflow/ui-blocks.json"
SHADCN = "https://ui.shadcn.com/r/styles/new-york-v4/registry.json"
BLOCK_TYPES = ("registry:block", "registry:page")
LIMIT = 30_000_000   # bytes: ui-agent's index is 2.4 MB (2027-01-01)
# The registries describe their blocks in English; the inventories are often in Italian. Also the words one thing goes by.
SAME = {
    "accesso": "login sign-in auth", "accedi": "login sign-in auth", "signin": "login auth", "sign": "login signup auth", "login": "auth",
    "registrazione": "signup auth", "iscrizione": "signup", "register": "signup", "password": "auth login", "codice": "otp two-factor", "verifica": "otp two-factor",
    "trovata": "404 service", "404": "service", "500": "service", "403": "service", "401": "service", "errore": "error 500 service", "error": "500 service",
    "offline": "service", "negato": "403 service", "forbidden": "403 service", "manutenzione": "maintenance service", "vuoto": "empty", "vuota": "empty",
    "impostazioni": "settings", "preferenze": "settings", "profilo": "profile account", "conto": "account", "squadra": "team members", "utenti": "users team members",
    "invito": "invite", "inviti": "invite", "ruoli": "roles permissions", "permessi": "permissions roles", "abbonamento": "subscription billing plan",
    "fatture": "invoice billing", "fattura": "invoice billing", "pagamento": "payment checkout", "pagamenti": "payments billing", "cassa": "checkout",
    "carrello": "cart", "ordine": "order", "ordini": "orders", "prezzi": "pricing", "prezzo": "price", "listino": "pricing price", "preventivo": "quote",
    "preventivi": "quote", "prodotto": "product", "prodotti": "products product catalog", "catalogo": "catalog products", "magazzino": "inventory stock",
    "cliente": "customer", "clienti": "customers", "cruscotto": "dashboard", "pannello": "dashboard panel", "riepilogo": "summary overview",
    "calendario": "calendar", "agenda": "calendar schedule", "prenotazione": "booking", "prenotazioni": "booking", "mappa": "map", "ricerca": "search", "cerca": "search",
    "notifiche": "notifications", "messaggi": "messages chat", "assistente": "assistant chat agent", "elenco": "list table", "lista": "list", "tabella": "table",
    "dettaglio": "detail", "scheda": "detail card", "caricamento": "upload", "file": "files upload", "allegati": "attachments files", "documenti": "documents files",
    "foto": "gallery photo", "galleria": "gallery", "visualizzatore": "viewer", "modello": "model viewer", "configuratore": "configurator", "confronto": "compare comparison",
    "recensioni": "reviews testimonials", "contatti": "contact", "domande": "faq", "aiuto": "help support", "novità": "changelog", "articolo": "article blog",
    "statistiche": "stats analytics", "rapporto": "report", "attività": "activity tasks", "cronologia": "history activity timeline", "esportazione": "export",
}
STOP = set("""a ad al alla alle ai agli an and are as at by con da dal dalla de dei del della delle degli di e ed for from gli i il in is it la le lo nel nella non o of on or
per page pagina pagine screen schermata shown su sul the to tra un una uno with è new nuovo nuova app dialog overlay panel card its one two what each app locale id slug""".split())


def words(text: str) -> list[str]:
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z]+(?=\d)|[a-z]+|\d{3}|3d", plain) if w not in STOP and len(w) > 1]


SAME = {words(k)[0]: [w for w in words(v)] for k, v in SAME.items() if words(k)}


def source(meta: dict, library: dict) -> str | None:
    """Where the chosen library lists its blocks. None: a library with no list this can read (MUI, Base UI…)."""
    registry = (meta.get("stack") or {}).get("ui_registry")
    if library.get("registry") and isinstance(registry, dict) and "{name}" in str(registry.get("url") or ""):
        return registry["url"].replace("{name}", "registry")
    return SHADCN if library.get("ui") == "shadcn" else None


def catalogue(data: object) -> list[dict]:
    """The blocks a screen can start from, without the variants of a single component and the single charts."""
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("it has no list of items: it is not a registry's registry.json")
    out = []
    for i in items:
        cats = [str(c) for c in i.get("categories") or []] if isinstance(i, dict) else []
        if not isinstance(i, dict) or i.get("type") not in BLOCK_TYPES or "variants" in cats or any(c.split("-")[0] == "charts" for c in cats):
            continue
        out.append({"name": str(i["name"]), "description": " ".join(str(i.get("description") or i.get("title") or "").split())[:400], "categories": cats})
    if not out:
        raise ValueError("it lists no block")
    return out


def read(root: Path, url: str, file: str = "") -> tuple[list[dict], str]:
    """(blocks, what to say of where they come from). Keeps a copy in the project; ValueError when there is no list at all."""
    try:
        if file:
            raw = Path(file).read_bytes()
        elif not url.startswith("https://"):
            raise ValueError("the registry's address is not https")
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "wireframe-canvas", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=40) as r:  # noqa: S310 — https, the registry the user chose
                raw = r.read(LIMIT)
        found = catalogue(json.loads(raw))
    except (OSError, ValueError) as e:
        kept = cached(root)
        if kept and kept.get("source") == url and not file:
            return kept["blocks"], f"{url} did not answer ({e}): the list of {kept['read_at'][:10]}"
        raise ValueError(f"{file or url}: {e}") from None
    (root / CACHE).write_text(json.dumps({"source": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "blocks": found},
                                         ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return found, url


def cached(root: Path) -> dict | None:
    try:
        d = json.loads((root / CACHE).read_text(encoding="utf-8"))
        return d if isinstance(d.get("blocks"), list) else None
    except (OSError, ValueError, AttributeError):
        return None


def rank(blocks: list[dict], text: str, most: int = 5) -> list[dict]:
    """The blocks whose words are nearest to the screen's. Words only: the agent reads the list and decides."""
    docs = [(set(words(b["name"] + " " + " ".join(b["categories"]))), set(words(b["description"]))) for b in blocks]
    seen: dict[str, int] = {}
    for strong, weak in docs:
        for w in strong | weak:
            seen[w] = seen.get(w, 0) + 1
    asked: dict[str, float] = {}
    for w in words(text):
        asked[w] = 1.0
        for other in SAME.get(w, []):
            asked[other] = max(asked.get(other, 0), 0.8)
    scored = []
    for b, (strong, weak) in zip(blocks, docs):
        score = sum(v * math.log(1 + len(blocks) / seen[w]) * (2 if w in strong else 1) for w, v in asked.items() if w in strong or w in weak)
        if score:
            scored.append((score, b))
    scored.sort(key=lambda x: (-x[0], x[1]["name"]))
    return [b for s, b in scored[:most] if s >= scored[0][0] * 0.4]


def named(cell: str) -> tuple[list[str], str]:
    """(the blocks a `Block` cell names, why there is none). `login-04` or `— no block has a 3D scene this size`."""
    text = cell.replace("`", "").strip()
    if re.match(r"[—–-]", text):
        return [], text.lstrip("—–- ").strip()
    return [x for x in re.split(r"[\s,+]+", text) if x], ""
