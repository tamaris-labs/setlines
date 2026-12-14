"""Contrat de l'API (étude méthode et dette, A3.2) : le schéma OpenAPI de FastAPI, écrit tel quel.

    cd backend && python scripts/contrat.py ../frontend/.openapi.json

Le schéma ne dépend que du code (routes et modèles Pydantic) : clés triées, numéro de version
retiré, il ne change que si l'API change. `scripts/contrat-api.sh` en tire les types TypeScript
de l'interface (`frontend/src/api/schema.ts`) ; le workflow Contrat vérifie qu'ils sont à jour.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
# Réglages fixes : le schéma ne doit pas varier avec l'environnement de la machine
os.environ.setdefault("SETLINE_ENV", "development")

# Une réponse porte toujours ses champs à valeur par défaut (aucune route n'utilise
# response_model_exclude_*) : obligatoires dans le schéma des réponses, facultatifs dans celui des
# requêtes. FastAPI sépare alors les modèles servant aux deux (« X-Input », « X-Output »).
from pydantic import BaseModel  # noqa: E402

BaseModel.model_config["json_schema_serialization_defaults_required"] = True

from app.main import app  # noqa: E402


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "../frontend/.openapi.json")
    schema = app.openapi()
    schema["info"].pop("version", None)
    out.write_text(json.dumps(schema, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    n = len(schema["components"]["schemas"])
    print(f"{out} : {len(schema['paths'])} adresses, {n} modèles")


if __name__ == "__main__":
    main()
