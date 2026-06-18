FROM node:20-slim

WORKDIR /app

# Copy dependency files
COPY package*.json ./

# Install only production dependencies
RUN npm ci --only=production

# Copy token server source code
COPY token_server.js .

# Default container port
ENV PORT=3001
EXPOSE 3001

CMD ["node", "token_server.js"]
