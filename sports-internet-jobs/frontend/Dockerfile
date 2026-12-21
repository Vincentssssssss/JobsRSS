ARG NODE_IMAGE=node:22-alpine
FROM ${NODE_IMAGE}

ARG NPM_REGISTRY=https://registry.npmjs.org/
WORKDIR /app

COPY package*.json /app/
RUN npm config set registry "${NPM_REGISTRY}" \
 && npm config set fetch-retries 5 \
 && npm config set fetch-retry-mintimeout 20000 \
 && npm config set fetch-retry-maxtimeout 120000 \
 && npm ci --no-audit --no-fund

COPY . /app
RUN npm run build

EXPOSE 3000
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0", "--port", "3000"]
