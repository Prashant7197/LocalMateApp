FROM node:22-alpine
WORKDIR /repo
COPY package.json ./
COPY apps/web/package.json apps/web/package.json
COPY apps/mobile/package.json apps/mobile/package.json
RUN npm install
COPY apps/web apps/web
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build -w @localmate/web
WORKDIR /repo/apps/web
USER node
EXPOSE 3000
CMD ["npm","start"]
