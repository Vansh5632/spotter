FROM node:22-bookworm@sha256:63538dfe497cc29dfafdda25ada09b46db68a3f4cc205abf1f5d6bf0913f3384 AS build
WORKDIR /workspace/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY contracts/ ../contracts/
COPY frontend/tsconfig.json frontend/vite.config.ts frontend/index.html ./
COPY frontend/public ./public
COPY frontend/src ./src
ARG VITE_MAPTILER_KEY
RUN npm run build

FROM nginx:stable-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce
COPY --from=build /workspace/frontend/dist/ /usr/share/nginx/html/
COPY infrastructure/nginx/default.conf /etc/nginx/templates/default.conf.template
