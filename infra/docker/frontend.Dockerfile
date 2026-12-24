# Build context: frontend/. Serves the built SPA and forwards /auth/* and /graphql to the API.
FROM node:26.15.1-trixie-slim AS build
RUN npm install --global pnpm@12.30.1
ENV CI=true
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile --ignore-scripts
COPY . .
RUN pnpm rebuild esbuild && pnpm run build

FROM node:26.15.1-trixie-slim
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build /app/.output .output
USER node
CMD ["node", ".output/server/index.mjs"]
