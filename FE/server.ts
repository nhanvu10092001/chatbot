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
  const BACKEND_URL = process.env.BACKEND_URL || "http://backend:8000";

  // Allow requests from all origins/hosts (including Private Network Access for LAN / external devices)
  app.use((req, res, next) => {
    const origin = req.headers.origin;
    if (origin) {
      res.setHeader("Access-Control-Allow-Origin", origin);
      res.setHeader("Access-Control-Allow-Credentials", "true");
    } else {
      res.setHeader("Access-Control-Allow-Origin", "*");
    }
    res.setHeader("Access-Control-Allow-Methods", "GET,HEAD,PUT,PATCH,POST,DELETE,OPTIONS");
    const reqHeaders = req.headers["access-control-request-headers"];
    if (reqHeaders) {
      res.setHeader("Access-Control-Allow-Headers", reqHeaders);
    } else {
      res.setHeader(
        "Access-Control-Allow-Headers",
        "Authorization, Content-Type, X-Browser-Session, X-API-Key, Accept, Origin, User-Agent, X-Requested-With, Cache-Control, Pragma"
      );
    }
    res.setHeader("Access-Control-Allow-Private-Network", "true");
    res.setHeader("Access-Control-Max-Age", "86400");
    if (req.method === "OPTIONS") {
      return res.sendStatus(204);
    }
    next();
  });

  const forwardAuthAndCookies = (req: express.Request, extra: Record<string, string> = {}) => {
    const headers: Record<string, string> = { ...extra };
    if (req.headers["authorization"]) {
      headers["authorization"] = String(req.headers["authorization"]);
    }
    if (req.headers["x-api-key"]) {
      headers["x-api-key"] = String(req.headers["x-api-key"]);
    }
    if (req.headers["cookie"]) {
      headers["cookie"] = String(req.headers["cookie"]);
    }
    if (req.headers["user-agent"]) {
      headers["user-agent"] = String(req.headers["user-agent"]);
    }
    return headers;
  };

  const forwardSetCookie = (response: Response, res: express.Response) => {
    const getSetCookie = (response.headers as any).getSetCookie;
    if (typeof getSetCookie === "function") {
      const cookies = getSetCookie.call(response.headers);
      if (cookies && cookies.length > 0) {
        res.setHeader("Set-Cookie", cookies);
        return;
      }
    }
    const rawSetCookie = response.headers.get("set-cookie");
    if (rawSetCookie) {
      res.setHeader("Set-Cookie", rawSetCookie);
    }
  };

  // Helper to proxy multipart/form-data uploads before express.json() consumes streams
  const proxyMultipartUpload = (targetPath: string) => async (req: express.Request, res: express.Response) => {
    try {
      const headers = forwardAuthAndCookies(req);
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

      forwardSetCookie(response, res);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      console.error(`Upload proxy error (${targetPath}):`, e);
      res.status(500).json({ error: e.message });
    }
  };

  // Register multipart upload routes BEFORE express.json()
  app.post("/api/voice/transcribe", proxyMultipartUpload("/api/voice/transcribe"));
  app.post("/api/files/upload", proxyMultipartUpload("/api/files/upload"));
  app.post("/api/files/chat-image", proxyMultipartUpload("/api/files/chat-image"));
  app.post("/api/files/chat-attachment", proxyMultipartUpload("/api/files/chat-attachment"));
  app.post("/api/documents/upload", proxyMultipartUpload("/api/documents/upload"));

  // Middleware to parse JSON request bodies
  app.use(express.json());

  // Voice Service Proxy (TTS synthesize returns binary audio/wav, health returns JSON)
  app.post("/api/voice/synthesize", async (req, res) => {
    try {
      const headers = forwardAuthAndCookies(req, { "Content-Type": "application/json" });
      const response = await fetch(`${BACKEND_URL}/api/voice/synthesize`, {
        method: "POST",
        headers,
        body: JSON.stringify(req.body),
      });
      forwardSetCookie(response, res);
      res.status(response.status);
      const contentType = response.headers.get("content-type");
      if (contentType) res.setHeader("Content-Type", contentType);
      const arrayBuffer = await response.arrayBuffer();
      res.send(Buffer.from(arrayBuffer));
    } catch (e: any) {
      console.error("Voice TTS proxy error:", e);
      res.status(500).json({ error: e.message });
    }
  });

  app.get("/api/voice/health", async (req, res) => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/voice/health`, {
        headers: forwardAuthAndCookies(req),
      });
      forwardSetCookie(response, res);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  // 1. WebSocket proxy for chat streaming
  const wsProxy = createProxyMiddleware({
    target: BACKEND_URL,
    ws: true,
    changeOrigin: true,
  });
  app.use("/ws", wsProxy);

  // 2. API: Unified Files & Legacy Documents Endpoints
  // Specific sub-paths must be registered BEFORE generic /:id parameter routes
  app.get(["/api/files/chunk/lookup", "/api/files/:id/chunks/:chunk_index"], async (req, res) => {
    try {
      const response = await fetch(`${BACKEND_URL}${req.originalUrl}`, {
        headers: forwardAuthAndCookies(req),
      });
      forwardSetCookie(response, res);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  app.get(["/api/files", "/api/documents", "/api/storage/files"], async (req, res) => {
    try {
      const queryParams = new URLSearchParams(req.query as any).toString();
      const targetUrl = queryParams
        ? `${BACKEND_URL}/api/files?${queryParams}`
        : `${BACKEND_URL}/api/files`;
      const response = await fetch(targetUrl, {
        headers: forwardAuthAndCookies(req),
      });
      forwardSetCookie(response, res);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  app.get(["/api/files/:id", "/api/documents/:id"], async (req, res) => {
    try {
      const response = await fetch(`${BACKEND_URL}/api/files/${req.params.id}`, {
        headers: forwardAuthAndCookies(req),
      });
      forwardSetCookie(response, res);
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
        headers: forwardAuthAndCookies(req),
      });
      forwardSetCookie(response, res);
      const data = await response.json();
      res.status(response.status).json(data);
    } catch (e: any) {
      res.status(500).json({ error: e.message });
    }
  });

  // Binary file content / thumbnail / temp image / sandbox file download streaming proxy
  app.get(
    [
      "/api/files/:id/content",
      "/api/files/:id/thumbnail",
      "/api/documents/:id/content",
      "/api/documents/:id/thumbnail",
      "/api/files/temp/*",
      "/api/chat/sandbox/download",
      "/api/chat/sandbox/download-zip",
    ],
    async (req, res) => {
      try {
        const response = await fetch(`${BACKEND_URL}${req.originalUrl}`, {
          headers: forwardAuthAndCookies(req),
        });
        forwardSetCookie(response, res);
        res.status(response.status);
        const contentType = response.headers.get("content-type");
        if (contentType) res.setHeader("Content-Type", contentType);
        const contentDisposition = response.headers.get("content-disposition");
        if (contentDisposition) res.setHeader("Content-Disposition", contentDisposition);
        const cacheControl = response.headers.get("cache-control");
        if (cacheControl) res.setHeader("Cache-Control", cacheControl);
        const arrayBuffer = await response.arrayBuffer();
        res.send(Buffer.from(arrayBuffer));
      } catch (e: any) {
        res.status(500).json({ error: e.message });
      }
    }
  );

  // 3. API: Daily Agent Memories, Tasks, Auth, Admin, Capabilities, Skills, Projects, Chat, Accounts & User Endpoints Proxy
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
      "/api/user",
      "/api/mcp-servers",
      "/api/accounts",
    ],
    async (req, res) => {
      try {
        const queryParams = new URLSearchParams(req.query as any).toString();
        const targetUrl = queryParams
          ? `${BACKEND_URL}${req.originalUrl.split("?")[0]}?${queryParams}`
          : `${BACKEND_URL}${req.originalUrl}`;

        const headers = forwardAuthAndCookies(req, { "Content-Type": "application/json" });

        const options: RequestInit = {
          method: req.method,
          headers,
        };
        if (req.method !== "GET" && req.method !== "HEAD") {
          options.body = JSON.stringify(req.body);
        }

        const response = await fetch(targetUrl, options);
        forwardSetCookie(response, res);
        const data = await response.json();
        res.status(response.status).json(data);
      } catch (e: any) {
        console.error("API proxy error:", e);
        res.status(500).json({ error: e.message });
      }
    }
  );

  // 5b. SSE proxy for real-time file status events (must stream, not buffer).
  app.use(
    "/api/internal/events",
    createProxyMiddleware({
      target: BACKEND_URL,
      changeOrigin: true,
      // Disable response buffering so SSE frames arrive immediately.
      selfHandleResponse: false,
      on: {
        proxyReq: (proxyReq, req) => {
          // Forward auth headers to the SSE endpoint.
          const authHeader = (req as express.Request).headers["authorization"];
          if (authHeader) proxyReq.setHeader("Authorization", authHeader);
          const cookie = (req as express.Request).headers["cookie"];
          if (cookie) proxyReq.setHeader("Cookie", cookie);
        },
      },
    })
  );

  // 6. General fallback proxy for any other /api/* routes
  app.use(
    "/api",
    createProxyMiddleware({
      target: BACKEND_URL,
      changeOrigin: true,
      pathRewrite: (_path, req) => (req as any).originalUrl,
    })
  );

  // Vite middleware for dev or static asset serving for prod
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: {
        middlewareMode: true,
        allowedHosts: true,
      },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    app.get("*", (req, res) => {
      res.set("Cache-Control", "no-cache, no-store, must-revalidate");
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  const server = app.listen(PORT, "0.0.0.0", () => {
    console.log(`Server running on http://0.0.0.0:${PORT}`);
  });
  server.on("upgrade", wsProxy.upgrade);
}

startServer();
