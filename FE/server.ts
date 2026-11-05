/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import express from "express";
import path from "path";
import { createServer as createViteServer } from "vite";
import { createProxyMiddleware } from "http-proxy-middleware";
import "dotenv/config";

async function startServer() {
  const app = express();
  const PORT = process.env.PORT ? parseInt(process.env.PORT, 10) : 3000;
  const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";

  // Helper to proxy multipart/form-data uploads before express.json() consumes streams
  const proxyMultipartUpload = (targetPath: string) => async (req: express.Request, res: express.Response) => {
    try {
      const headers: Record<string, string> = {};
      if (req.headers["content-type"]) {
        headers["content-type"] = req.headers["content-type"];
      }

      const response = await fetch(`${BACKEND_URL}${targetPath}`, {
        method: "POST",
        headers,
        body: req as any,
        // @ts-ignore
        duplex: "half",
      });

      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      console.error(`Upload proxy error (${targetPath}):`, e);
      res.status(500).json({ error: e.message });
    }
  };

  // Register multipart upload routes BEFORE express.json()
  app.post("/api/files/upload", proxyMultipartUpload("/api/files/upload"));
  app.post("/api/files/chat-image", proxyMultipartUpload("/api/files/chat-image"));
  app.post("/api/documents/upload", proxyMultipartUpload("/api/documents/upload"));

  // Middleware to parse JSON request bodies
  app.use(express.json());

  // 1. API: Check configuration status
  app.get("/api/config", async (req, res) => {
    if (process.env.ANTHROPIC_API_KEY || process.env.OPENAI_API_KEY) {
      return res.json({
        hasSystemKey: true,
      });
    }
    try {
      const response = await fetch(`${BACKEND_URL}/api/config`);
      const data = await response.json();
      res.json(data);
    } catch (e) {
      res.json({ hasSystemKey: false });
    }
  });

  // 2. API: Verify custom or system API key (delegate to backend)
  app.post("/api/verify-key", async (req, res) => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/verify-key`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(req.body),
      });
      const data = await response.json();
      return res.json(data);
    } catch (e: any) {
      console.error("API Key validation error:", e);
      return res.status(400).json({
        valid: false,
        message: `Backend connection error: ${e.message}`,
      });
    }
  });

  // 3. WebSocket proxy for chat streaming
  const wsProxy = createProxyMiddleware({
    target: BACKEND_URL,
    ws: true,
    changeOrigin: true,
  });
  app.use("/ws", wsProxy);

  // 4. API: Unified Files & Legacy Documents Endpoints
  app.get(["/api/files", "/api/documents"], async (req, res) => {
    try {
      const queryParams = new URLSearchParams(req.query as any).toString();
      const targetUrl = queryParams
        ? `${BACKEND_URL}/api/files?${queryParams}`
        : `${BACKEND_URL}/api/files`;
      const response = await fetch(targetUrl);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  app.get(["/api/files/:id", "/api/documents/:id"], async (req, res) => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/files/${req.params.id}`);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  app.delete(["/api/files/:id", "/api/documents/:id"], async (req, res) => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/files/${req.params.id}`, {
        method: "DELETE",
      });
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  // Binary file content / thumbnail / temp image streaming proxy
  app.get(
    [
      "/api/files/:id/content",
      "/api/files/:id/thumbnail",
      "/api/documents/:id/content",
      "/api/documents/:id/thumbnail",
      "/api/files/temp/*",
    ],
    async (req, res) => {
      try {
        const response = await fetch(`${BACKEND_URL}${req.originalUrl}`);
        res.status(response.status);
        const contentType = response.headers.get("content-type");
        if (contentType) res.setHeader("Content-Type", contentType);
        const cacheControl = response.headers.get("cache-control");
        if (cacheControl) res.setHeader("Cache-Control", cacheControl);
        const arrayBuffer = await response.arrayBuffer();
        res.send(Buffer.from(arrayBuffer));
      } catch (e: any) {
        res.status(500).json({ error: e.message });
      }
    }
  );

  // 5. API: Daily Agent Memories, Tasks, Auth, Admin, Capabilities, Skills, Projects & Chat Endpoints Proxy
  app.use(
    [
      "/api/memories",
      "/api/tasks",
      "/api/community",
      "/api/auth",
      "/api/admin",
      "/api/capabilities",
      "/api/skills",
      "/api/projects",
      "/api/chat",
    ],
    async (req, res) => {
      try {
        const queryParams = new URLSearchParams(req.query as any).toString();
        const targetUrl = queryParams
          ? `${BACKEND_URL}${req.originalUrl.split("?")[0]}?${queryParams}`
          : `${BACKEND_URL}${req.originalUrl}`;

        const headers: Record<string, string> = { "Content-Type": "application/json" };
        if (req.headers["x-api-key"]) {
          headers["x-api-key"] = String(req.headers["x-api-key"]);
        }
        if (req.headers["authorization"]) {
          headers["authorization"] = String(req.headers["authorization"]);
        }

        const options: RequestInit = {
          method: req.method,
          headers,
        };
        if (req.method !== "GET" && req.method !== "HEAD") {
          options.body = JSON.stringify(req.body);
        }

        const response = await fetch(targetUrl, options);
        const data = await response.json();
        res.status(response.status).json(data);
      } catch (e: any) {
        console.error("API proxy error:", e);
        res.status(500).json({ error: e.message });
      }
    }
  );

  // 6. General fallback proxy for any other /api/* routes
  app.use(
    "/api",
    createProxyMiddleware({
      target: BACKEND_URL,
      changeOrigin: true,
    })
  );

  // Vite middleware for dev or static asset serving for prod
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    app.get("*", (req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  const server = app.listen(PORT, "0.0.0.0", () => {
    console.log(`Server running on http://0.0.0.0:${PORT}`);
  });
  server.on("upgrade", wsProxy.upgrade);
}

startServer();
