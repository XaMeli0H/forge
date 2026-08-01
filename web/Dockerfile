FROM node:22-alpine
WORKDIR /srv/web
COPY package*.json ./
RUN npm ci
COPY . .
CMD ["npm", "run", "dev", "--", "--host"]
