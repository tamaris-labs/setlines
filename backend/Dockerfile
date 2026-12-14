# Dossier réseau au nom de chaque personne (1.0.8) : gssapi et krb5 n'ont pas de roue Linux ;
# compilés ici contre libkrb5, avec empreintes vérifiées. L'image ne garde que les bibliothèques
# d'exécution de Kerberos, ni compilateur ni en-têtes.
FROM python:3.12.16-slim AS kerberos
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libkrb5-dev \
 && rm -rf /var/lib/apt/lists/*
COPY requirements-samba.txt ./
RUN pip wheel --no-cache-dir --require-hashes --no-deps -r requirements-samba.txt -w /wheels

FROM python:3.12.16-slim

# BYTECODE=1 (kit d'installation) : le serveur n'est livré que compilé (.pyc), sans les fichiers
# source. LICENSE_ID : licence déclarée dans les métadonnées du paquet installé.
ARG BYTECODE=0
ARG LICENSE_ID=EUPL-1.2
# EDITION (0.6.0) : « pro » (par défaut, image setline-api-pro) ou « socle » (setline-api, sous
# EUPL) : le socle est construit sans app/pro/, qui n'y laisse aucune trace
ARG EDITION=pro
# BUILD : commit d'où vient l'image, affiché par /api/health (rattacher une anomalie à un build)
ARG BUILD=dev
# Version publiée (étiquette sans le « v ») : affichée par /api/health ; vide hors publication
ARG RELEASE=

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SETLINE_BUILD=${BUILD} SETLINE_RELEASE=${RELEASE}
WORKDIR /app

# Dépendances figées et vérifiées par empreinte (B-07, rc.25) : deux constructions du même commit
# installent les mêmes paquets ; le paquet lui-même ensuite, sans nouvelle résolution
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
# Kerberos (1.0.8) : bibliothèque d'exécution (GSSAPI, krb5), puis les roues construites plus haut
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgssapi-krb5-2 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=kerberos /wheels /tmp/wheels
RUN pip install --no-cache-dir --no-index --no-deps /tmp/wheels/*.whl && rm -rf /tmp/wheels
COPY app ./app
RUN if [ "$EDITION" = "socle" ]; then rm -rf app/pro; fi
# Jeux de démonstration et d'exemple (A3.3), hors du code de l'application, même paquet installé
COPY demo ./demo
RUN sed -i "s/^license = .*/license = \"${LICENSE_ID}\"/" pyproject.toml \
 && pip install --no-cache-dir --no-deps . \
 && if [ "$BYTECODE" = "1" ]; then \
      site=$(python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])") \
      && python -m compileall -b -q /app/app /app/demo "$site/app" "$site/demo" \
      && find /app/app /app/demo "$site/app" "$site/demo" -name '*.py' -delete \
      && find /app/app /app/demo "$site/app" "$site/demo" -name '__pycache__' -type d -prune -exec rm -rf {} + \
      && rm -f pyproject.toml requirements.txt ; \
    fi

COPY alembic.ini ./
COPY migrations ./migrations
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
COPY demarrer.sh /usr/local/bin/setline-demarrer

# Utilisateur sans privilège ; l'entrée lui rend le stockage puis lui passe la main
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin setline \
 && mkdir -p /app/storage && chown setline:setline /app/storage \
 && chmod 755 /usr/local/bin/docker-entrypoint.sh /usr/local/bin/setline-demarrer

EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
# Migrations avec le compte propriétaire, puis le serveur avec son login sans privilège (B-19)
CMD ["setline-demarrer"]
