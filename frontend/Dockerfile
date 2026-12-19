# Frontend «Определитель типа сайта» (React + Vite, dev-сервер по ТЗ)
FROM node:22-alpine

WORKDIR /app

# Зависимости — отдельным слоем (кэшируется)
COPY package.json package-lock.json* ./
RUN npm install

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
