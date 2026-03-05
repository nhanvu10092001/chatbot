import { useState, useRef, useEffect } from "react";
import {
  Box, Typography, TextField, Button, Paper, CircularProgress,
  Divider, IconButton, Alert, Tooltip,
  Dialog, DialogTitle, DialogContent, DialogActions, Chip,
} from "@mui/material";
import SendIcon from "@mui/icons-material/Send";
import SmartToyIcon from "@mui/icons-material/SmartToy";
import PersonIcon from "@mui/icons-material/Person";
import AddIcon from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/Delete";
import AttachFileIcon from "@mui/icons-material/AttachFile";
import InsertDriveFileIcon from "@mui/icons-material/InsertDriveFile";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ForumIcon from "@mui/icons-material/Forum";
import api from "../api/authApi";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";
const THREAD_SIDEBAR_WIDTH = 260;

export default function ChatbotApp() {
  const [threads, setThreads] = useState([]);
  const [activeThreadId, setActiveThreadId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [streamingContent, setStreamingContent] = useState("");
  const [uploadMsg, setUploadMsg] = useState({ type: "", text: "" });
  const [threadFiles, setThreadFiles] = useState([]);
  const fileInputRef = useRef(null);
  const chatEndRef = useRef(null);
  const [newThreadDialog, setNewThreadDialog] = useState(false);
  const [newThreadTitle, setNewThreadTitle] = useState("");
  const [threadSidebarOpen, setThreadSidebarOpen] = useState(true);

  useEffect(() => { loadThreads(); }, []);

  useEffect(() => {
    if (activeThreadId) {
      if (!loading) {
        loadMessages(activeThreadId);
        loadThreadFiles(activeThreadId);
      }
    } else {
      setMessages([]);
      setThreadFiles([]);
    }
  }, [activeThreadId, loading]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent]);

  const loadThreads = async () => {
    try {
      const res = await api.get("/chatbot/threads");
      setThreads(res.data);
    } catch (err) {
      console.error("Failed to load threads:", err);
    }
  };

  const loadMessages = async (threadId) => {
    try {
      const res = await api.get(`/chatbot/threads/${threadId}/messages`);
      setMessages(res.data.map((m) => ({ role: m.role, content: m.content })));
    } catch (err) {
      console.error("Failed to load messages:", err);
      setMessages([]);
    }
  };

  const loadThreadFiles = async (threadId) => {
    try {
      const res = await api.get(`/chatbot/threads/${threadId}/files`);
      setThreadFiles(res.data);
    } catch (err) {
      setThreadFiles([]);
    }
  };

  const handleCreateThread = async () => {
    try {
      const res = await api.post("/chatbot/threads", { title: newThreadTitle || undefined });
      setNewThreadDialog(false);
      setNewThreadTitle("");
      await loadThreads();
      setActiveThreadId(res.data.thread_id);
    } catch (err) {
      console.error("Failed to create thread:", err);
    }
  };

  const handleDeleteThread = async (threadId) => {
    if (!threadId) return;
    try {
      await api.delete(`/chatbot/threads/${threadId}`);
      if (activeThreadId === threadId) {
        setActiveThreadId(null);
        setMessages([]);
        setThreadFiles([]);
      }
      await loadThreads();
    } catch (err) {
      console.error("Failed to delete thread:", err);
    }
  };

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const userMsg = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: userMsg }]);
    setLoading(true);
    setStreamingContent("");

    try {
      const token = localStorage.getItem("access_token");
      const response = await fetch(`${API_BASE}/chatbot/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: userMsg,
          thread_id: activeThreadId || undefined,
        }),
      });

      if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let accumulated = "";
      let newThreadId = activeThreadId;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        for (const line of text.split("\n")) {
          if (line.startsWith("data: ")) {
            try {
              const data = JSON.parse(line.slice(6));
              if (!newThreadId && data.thread_id) {
                newThreadId = data.thread_id;
                setActiveThreadId(newThreadId);
              }
              if (data.type === "content") {
                accumulated += data.content;
                setStreamingContent(accumulated);
              } else if (data.type === "end") {
                if (accumulated) {
                  setMessages((prev) => [...prev, { role: "assistant", content: accumulated }]);
                  setStreamingContent("");
                  accumulated = "";
                }
              } else if (data.type === "error") {
                setMessages((prev) => [...prev, { role: "assistant", content: "❌ " + data.content }]);
                setStreamingContent("");
              }
            } catch { /* ignore incomplete chunks */ }
          }
        }
      }
      await loadThreads();
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", content: "❌ " + (err.message || "Connection error") }]);
      setStreamingContent("");
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !activeThreadId) return;
    setUploadMsg({ type: "", text: "" });
    const formData = new FormData();
    formData.append("file", file);
    try {
      const res = await api.post(`/chatbot/threads/${activeThreadId}/files`, formData);
      setUploadMsg({ type: "success", text: `"${res.data.file_name}" uploaded!` });
      loadThreadFiles(activeThreadId);
    } catch (err) {
      setUploadMsg({ type: "error", text: err.response?.data?.detail || "Upload failed" });
    }
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const renderMessage = (content, role) => {
    if (role === "assistant") {
      return (
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            p: ({ children }) => (
              <Typography variant="body2" sx={{ mb: 0.5, "&:last-child": { mb: 0 } }}>{children}</Typography>
            ),
            code: ({ inline, children, ...props }) =>
              inline ? (
                <Box component="code" sx={{ px: 0.6, py: 0.2, borderRadius: 1, bgcolor: "rgba(0,0,0,.06)", fontSize: "0.85em", fontFamily: "monospace" }} {...props}>{children}</Box>
              ) : (
                <Box component="pre" sx={{ p: 1.5, borderRadius: 2, bgcolor: "#1e1e1e", color: "#d4d4d4", overflow: "auto", fontSize: "0.85em", fontFamily: "monospace", my: 1 }}>
                  <code {...props}>{children}</code>
                </Box>
              ),
            ul: ({ children }) => <Box component="ul" sx={{ pl: 2, my: 0.5 }}>{children}</Box>,
            ol: ({ children }) => <Box component="ol" sx={{ pl: 2, my: 0.5 }}>{children}</Box>,
            li: ({ children }) => <Typography component="li" variant="body2" sx={{ mb: 0.3 }}>{children}</Typography>,
            h1: ({ children }) => <Typography variant="h6" fontWeight={700} sx={{ mt: 1, mb: 0.5 }}>{children}</Typography>,
            h2: ({ children }) => <Typography variant="subtitle1" fontWeight={700} sx={{ mt: 1, mb: 0.5 }}>{children}</Typography>,
            h3: ({ children }) => <Typography variant="subtitle2" fontWeight={700} sx={{ mt: 0.5, mb: 0.3 }}>{children}</Typography>,
            table: ({ children }) => (
              <Box component="table" sx={{ borderCollapse: "collapse", width: "100%", my: 1, "& th, & td": { border: "1px solid #ddd", px: 1, py: 0.5, fontSize: "0.85em" }, "& th": { bgcolor: "#f5f5f5", fontWeight: 600 } }}>{children}</Box>
            ),
          }}
        >
          {content}
        </ReactMarkdown>
      );
    }
    return <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{content}</Typography>;
  };

  const activeThread = threads.find((t) => t.thread_id === activeThreadId);

  return (
    <Box sx={{ display: "flex", flex: 1, gap: 2, minHeight: 0 }}>
      {/* ─── Thread Sidebar ─── */}
      <Box
        sx={{
          width: threadSidebarOpen ? THREAD_SIDEBAR_WIDTH : 0,
          minWidth: threadSidebarOpen ? THREAD_SIDEBAR_WIDTH : 0,
          overflow: "hidden",
          display: "flex",
          flexDirection: "column",
          transition: "width 0.25s ease, min-width 0.25s ease",
          flexShrink: 0,
        }}
      >
        {/* Sidebar header */}
        <Box
          sx={{
            background: "linear-gradient(195deg, #42424a, #191919)",
            borderRadius: 3,
            py: 1.5, px: 2,
            display: "flex", alignItems: "center", justifyContent: "space-between",
            boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(64,64,64,.4)",
            mb: 1.5,
          }}
        >
          <Box display="flex" alignItems="center" gap={1}>
            <ForumIcon sx={{ color: "#fff", fontSize: 20 }} />
            <Typography variant="subtitle2" color="#fff" fontWeight={600} noWrap>
              Threads
            </Typography>
          </Box>
          <Box display="flex" gap={0.5}>
            <Tooltip title="New Thread">
              <IconButton size="small" onClick={() => setNewThreadDialog(true)}
                sx={{ color: "#fff", "&:hover": { bgcolor: "rgba(255,255,255,.15)" } }}>
                <AddIcon sx={{ fontSize: 18 }} />
              </IconButton>
            </Tooltip>
            <Tooltip title="Hide sidebar">
              <IconButton size="small" onClick={() => setThreadSidebarOpen(false)}
                sx={{ color: "rgba(255,255,255,.6)", "&:hover": { bgcolor: "rgba(255,255,255,.15)", color: "#fff" } }}>
                <ChevronLeftIcon sx={{ fontSize: 18 }} />
              </IconButton>
            </Tooltip>
          </Box>
        </Box>

        {/* Thread list */}
        <Box sx={{
          flex: 1, overflowY: "auto", px: 0.5,
          bgcolor: "#fff", borderRadius: 3, boxShadow: 1,
        }}>
          {threads.length === 0 ? (
            <Box textAlign="center" py={4} px={1}>
              <ChatBubbleOutlineIcon sx={{ fontSize: 36, color: "#d2d6da", mb: 1 }} />
              <Typography variant="body2" color="text.secondary" sx={{ fontSize: 13 }}>
                No conversations yet
              </Typography>
              <Button
                size="small" startIcon={<AddIcon />}
                onClick={() => setNewThreadDialog(true)}
                sx={{ mt: 1, textTransform: "none", fontSize: 12 }}
              >
                Start a chat
              </Button>
            </Box>
          ) : (
            <Box sx={{ p: 1 }}>
              {threads.map((t) => {
                const isActive = t.thread_id === activeThreadId;
                return (
                  <Box
                    key={t.thread_id}
                    onClick={() => setActiveThreadId(t.thread_id)}
                    sx={{
                      px: 1.5, py: 1.2, mb: 0.5, borderRadius: 2, cursor: "pointer",
                      display: "flex", alignItems: "center", justifyContent: "space-between",
                      transition: "all 0.15s ease",
                      ...(isActive
                        ? {
                            background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                            color: "#fff",
                            boxShadow: "0 3px 12px rgba(26,115,232,.3)",
                          }
                        : {
                            "&:hover": { bgcolor: "#f0f2f5" },
                          }),
                    }}
                  >
                    <Box sx={{ minWidth: 0, flex: 1 }}>
                      <Typography
                        variant="body2" fontWeight={isActive ? 600 : 400} noWrap
                        sx={{ fontSize: 13, color: isActive ? "#fff" : "text.primary" }}
                      >
                        {t.title || "Untitled"}
                      </Typography>
                      <Typography
                        variant="caption" noWrap
                        sx={{ fontSize: 11, color: isActive ? "rgba(255,255,255,.7)" : "text.secondary" }}
                      >
                        {t.message_count || 0} messages
                      </Typography>
                    </Box>
                    <Tooltip title="Delete">
                      <IconButton
                        size="small"
                        onClick={(e) => { e.stopPropagation(); handleDeleteThread(t.thread_id); }}
                        sx={{
                          ml: 0.5, p: 0.4, opacity: 0,
                          color: isActive ? "rgba(255,255,255,.7)" : "#999",
                          "&:hover": { color: isActive ? "#fff" : "#ff6b6b", opacity: 1 },
                          ".MuiBox-root:hover > &": { opacity: 0.7 },
                        }}
                      >
                        <DeleteIcon sx={{ fontSize: 16 }} />
                      </IconButton>
                    </Tooltip>
                  </Box>
                );
              })}
            </Box>
          )}
        </Box>
      </Box>

      {/* ─── Chat Area ─── */}
      <Box sx={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0 }}>
        {/* Chat header bar */}
        <Box
          sx={{
            background: "linear-gradient(195deg, #42424a, #191919)",
            borderRadius: 3,
            py: 1.5, px: 2.5,
            display: "flex", alignItems: "center", gap: 1.5,
            boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(64,64,64,.4)",
            mb: 1.5,
          }}
        >
          {!threadSidebarOpen && (
            <Tooltip title="Show threads">
              <IconButton size="small" onClick={() => setThreadSidebarOpen(true)}
                sx={{ color: "#fff", "&:hover": { bgcolor: "rgba(255,255,255,.15)" } }}>
                <ForumIcon sx={{ fontSize: 20 }} />
              </IconButton>
            </Tooltip>
          )}
          <SmartToyIcon sx={{ color: "#fff", fontSize: 24 }} />
          <Typography variant="subtitle1" color="#fff" fontWeight={600} noWrap sx={{ flex: 1 }}>
            {activeThread ? (activeThread.title || "Untitled") : " Chat"}
          </Typography>

          {/* Files chips inline */}
          {activeThreadId && threadFiles.length > 0 && (
            <Box display="flex" gap={0.5} flexWrap="wrap">
              {threadFiles.map((f) => (
                <Chip
                  key={f.file_id}
                  icon={<InsertDriveFileIcon sx={{ fontSize: 13, color: "rgba(255,255,255,.7) !important" }} />}
                  label={f.file_name}
                  size="small"
                  sx={{ fontSize: 11, color: "#fff", borderColor: "rgba(255,255,255,.3)", height: 24 }}
                  variant="outlined"
                />
              ))}
            </Box>
          )}
        </Box>

        {/* Messages + Input — fills remaining space */}
        <Box sx={{
          flex: 1, display: "flex", flexDirection: "column", minHeight: 0,
          bgcolor: "#fff", borderRadius: 3, boxShadow: 1, overflow: "hidden",
        }}>
          {/* Message area */}
          <Box sx={{ flex: 1, overflowY: "auto", px: 3, py: 2 }}>
            {!activeThreadId && messages.length === 0 ? (
              <Box textAlign="center" py={10}>
                <SmartToyIcon sx={{ fontSize: 72, color: "#d2d6da", mb: 2 }} />
                <Typography variant="h5" color="text.secondary" fontWeight={500}>
                  Welcome to  Assistant
                </Typography>
                <Typography variant="body1" color="text.secondary" sx={{ mt: 1, mb: 3 }}>
                  Create a new thread to start chatting
                </Typography>
                <Button
                  variant="contained"
                  startIcon={<AddIcon />}
                  onClick={() => setNewThreadDialog(true)}
                  sx={{ textTransform: "none", px: 4, py: 1.2 }}
                >
                  New Conversation
                </Button>
              </Box>
            ) : messages.length === 0 && activeThreadId ? (
              <Box textAlign="center" py={10}>
                <SmartToyIcon sx={{ fontSize: 56, color: "#d2d6da", mb: 1 }} />
                <Typography variant="body1" color="text.secondary">
                  Send a message to start the conversation
                </Typography>
              </Box>
            ) : (
              messages.map((msg, i) => (
                <Box
                  key={i}
                  sx={{
                    display: "flex",
                    justifyContent: msg.role === "user" ? "flex-end" : "flex-start",
                    mb: 2,
                  }}
                >
                  <Paper
                    elevation={0}
                    sx={{
                      px: 2.5, py: 1.5, maxWidth: "75%", borderRadius: 3,
                      ...(msg.role === "user"
                        ? { background: "linear-gradient(195deg, #49a3f1, #1A73E8)", color: "#fff" }
                        : { background: "#f0f2f5", color: "text.primary" }),
                    }}
                  >
                    <Box display="flex" alignItems="center" gap={0.5} mb={0.5}>
                      {msg.role === "user" ? <PersonIcon sx={{ fontSize: 15 }} /> : <SmartToyIcon sx={{ fontSize: 15 }} />}
                      <Typography variant="caption" fontWeight={600}>
                        {msg.role === "user" ? "You" : ""}
                      </Typography>
                    </Box>
                    {renderMessage(msg.content, msg.role)}
                  </Paper>
                </Box>
              ))
            )}

            {/* Streaming */}
            {streamingContent && (
              <Box sx={{ display: "flex", justifyContent: "flex-start", mb: 2 }}>
                <Paper elevation={0} sx={{ px: 2.5, py: 1.5, maxWidth: "75%", borderRadius: 3, background: "#f0f2f5" }}>
                  <Box display="flex" alignItems="center" gap={0.5} mb={0.5}>
                    <SmartToyIcon sx={{ fontSize: 15 }} />
                    <Typography variant="caption" fontWeight={600}></Typography>
                    <CircularProgress size={10} sx={{ ml: 0.5 }} />
                  </Box>
                  {renderMessage(streamingContent, "assistant")}
                </Paper>
              </Box>
            )}

            {loading && !streamingContent && (
              <Box display="flex" justifyContent="flex-start" mb={1}>
                <Paper elevation={0} sx={{ px: 2.5, py: 1.5, borderRadius: 3, background: "#f0f2f5", display: "flex", alignItems: "center", gap: 1 }}>
                  <CircularProgress size={16} />
                  <Typography variant="caption" color="text.secondary">Thinking...</Typography>
                </Paper>
              </Box>
            )}
            <div ref={chatEndRef} />
          </Box>

          <Divider />

          {/* Upload alert */}
          {uploadMsg.text && (
            <Alert
              severity={uploadMsg.type}
              sx={{ mx: 2, mt: 1, borderRadius: 2, py: 0 }}
              onClose={() => setUploadMsg({ type: "", text: "" })}
            >
              {uploadMsg.text}
            </Alert>
          )}

          {/* Input bar */}
          <Box sx={{ p: 2, display: "flex", gap: 1, alignItems: "center" }}>
            <input type="file" ref={fileInputRef} hidden accept=".pdf,.xlsx,.xls,.txt,.csv,.png,.jpg,.jpeg,.gif,.webp" onChange={handleFileUpload} />
            <Tooltip title={activeThreadId ? "Upload file" : "Select a thread first"}>
              <span>
                <IconButton
                  onClick={() => fileInputRef.current?.click()}
                  disabled={!activeThreadId}
                  sx={{
                    color: activeThreadId ? "#7B809A" : "#d2d6da",
                    "&:hover": { color: "#1A73E8", bgcolor: "rgba(26,115,232,.06)" },
                  }}
                >
                  <AttachFileIcon />
                </IconButton>
              </span>
            </Tooltip>

            <TextField
              fullWidth
              size="small"
              placeholder={activeThreadId ? "Type your message..." : "Create a thread to start chatting..."}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); }
              }}
              multiline
              maxRows={4}
              sx={{ "& .MuiOutlinedInput-root": { borderRadius: 3 } }}
            />
            <Button
              onClick={handleSend}
              disabled={loading || !input.trim()}
              sx={{
                minWidth: 48, height: 40, borderRadius: 3, color: "#fff",
                background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                "&:hover": { background: "linear-gradient(195deg, #1A73E8, #115293)" },
                "&.Mui-disabled": { background: "#d2d6da", color: "#fff" },
              }}
            >
              <SendIcon sx={{ fontSize: 20 }} />
            </Button>
          </Box>
        </Box>
      </Box>

      {/* New Thread Dialog */}
      <Dialog open={newThreadDialog} onClose={() => setNewThreadDialog(false)} maxWidth="xs" fullWidth PaperProps={{ sx: { borderRadius: 3 } }}>
        <DialogTitle sx={{ fontWeight: 600 }}>New Conversation</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus fullWidth size="small" label="Title (optional)" placeholder="e.g. Project Discussion"
            value={newThreadTitle} onChange={(e) => setNewThreadTitle(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleCreateThread()} sx={{ mt: 1 }}
          />
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={() => setNewThreadDialog(false)} sx={{ textTransform: "none" }}>Cancel</Button>
          <Button variant="contained" onClick={handleCreateThread} sx={{ textTransform: "none" }}>Create</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
