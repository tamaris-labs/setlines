FROM node:22.20.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# EDITION (0.6.0) : « socle » construit sans src/pro/ (setline-web) ; « pro » avec (setline-web-pro)
ARG EDITION=pro
RUN if [ "$EDITION" = "socle" ]; then rm -rf src/pro; fi
# Identité de livraison (audit du 30 octobre, T1) : même commit et même version que l'API
ARG BUILD=dev
ARG RELEASE=
RUN SETLINE_BUILD=$BUILD SETLINE_RELEASE=$RELEASE SETLINE_BUILT_AT=$(date -u +%Y-%m-%dT%H:%MZ) npm run build

FROM nginx:1.28.3-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Serveur de tuiles de la carte des sites ajouté à la CSP au démarrage (SETLINE_MAP_TILES)
COPY csp-tuiles.sh /docker-entrypoint.d/30-setline-csp-tuiles.sh
RUN chmod 755 /docker-entrypoint.d/30-setline-csp-tuiles.sh
# Nom et icône de l'application installée : « Setlines Démo », « Setlines Essai » (SETLINE_INSTANCE_LABEL)
COPY instance-libelle.sh /docker-entrypoint.d/40-setline-instance-libelle.sh
RUN chmod 755 /docker-entrypoint.d/40-setline-instance-libelle.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
