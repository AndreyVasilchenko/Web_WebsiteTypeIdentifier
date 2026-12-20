# Frontend «Определитель типа сайта»: production-сборка + nginx.
# Dev-сервер Vite (npm run dev) в контейнер не входит и наружу не публикуется.

# --- Этап сборки ---
FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# --- Этап раздачи ---
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
