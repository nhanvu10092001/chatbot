import { useState, useRef } from "react";
import {
  Box, Card, Typography, TextField, Button, Grid, Paper, CircularProgress,
  Divider, IconButton, Alert, Chip,
} from "@mui/material";
import SendIcon from "@mui/icons-material/Send";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import SmartToyIcon from "@mui/icons-material/SmartToy";
import PersonIcon from "@mui/icons-material/Person";
import api from "../api/authApi";

export default function ChatbotApp() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState("session-" + Date.now());
  const [loading, setLoading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState({ type: "", text: "" });
  const fileInputRef = useRef(null);
  const chatEndRef = useRef(null);

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const userMsg = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: userMsg }]);
    setLoading(true);
    try {
      const res = await api.post("/auto_quotation/chat_with_agent", {
        message: userMsg, session_id: sessionId,
      });
      setMessages((prev) => [...prev, { role: "assistant", content: typeof res.data === "string" ? res.data : JSON.stringify(res.data) }]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", content: "❌ " + (err.response?.data?.detail || "Error") }]);
    } finally {
      setLoading(false);
      setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: "smooth" }), 100);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadMsg({ type: "", text: "" });
    const formData = new FormData();
    formData.append("file", file);
    try {
      const res = await api.post("/file_upload/gen/", formData);
      setUploadMsg({ type: "success", text: `File "${file.name}" uploaded successfully!` });
    } catch (err) {
      setUploadMsg({ type: "error", text: err.response?.data?.detail || "Upload failed" });
    }
  };

  return (
    <Box pt={6} pb={3}>
      <Grid container spacing={3}>
        {/* Chat Area */}
        <Grid item xs={12} lg={8}>
          <Card sx={{ display: "flex", flexDirection: "column", height: 600 }}>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #42424a, #191919)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(64,64,64,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">
                💬 Auto Quotation Chat
              </Typography>
            </Box>

            {/* Messages */}
            <Box sx={{ flex: 1, overflowY: "auto", p: 2 }}>
              {messages.length === 0 && (
                <Box textAlign="center" py={8}>
                  <SmartToyIcon sx={{ fontSize: 64, color: "#d2d6da", mb: 2 }} />
                  <Typography variant="body1" color="text.secondary">
                    Start a conversation with Auto Quotation Agent
                  </Typography>
                </Box>
              )}
              {messages.map((msg, i) => (
                <Box key={i} sx={{ display: "flex", justifyContent: msg.role === "user" ? "flex-end" : "flex-start", mb: 1.5 }}>
                  <Paper sx={{
                    px: 2, py: 1.2, maxWidth: "75%", borderRadius: 3,
                    ...(msg.role === "user"
                      ? { background: "linear-gradient(195deg, #49a3f1, #1A73E8)", color: "#fff" }
                      : { background: "#f0f2f5", color: "text.primary" }),
                  }}>
                    <Box display="flex" alignItems="center" gap={0.5} mb={0.3}>
                      {msg.role === "user" ? <PersonIcon sx={{ fontSize: 14 }} /> : <SmartToyIcon sx={{ fontSize: 14 }} />}
                      <Typography variant="caption" fontWeight={600}>
                        {msg.role === "user" ? "You" : "Agent"}
                      </Typography>
                    </Box>
                    <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{msg.content}</Typography>
                  </Paper>
                </Box>
              ))}
              {loading && <Box display="flex" justifyContent="flex-start" mb={1}>
                <Paper sx={{ px: 2, py: 1.5, borderRadius: 3, background: "#f0f2f5" }}>
                  <CircularProgress size={18} />
                </Paper>
              </Box>}
              <div ref={chatEndRef} />
            </Box>

            <Divider />
            {/* Input */}
            <Box sx={{ p: 2, display: "flex", gap: 1, alignItems: "center" }}>
              <TextField fullWidth size="small" placeholder="Type your message..."
                value={input} onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSend()}
                sx={{ "& .MuiOutlinedInput-root": { borderRadius: 3 } }} />
              <Button onClick={handleSend} disabled={loading || !input.trim()}
                sx={{
                  minWidth: 48, height: 40, borderRadius: 3, color: "#fff",
                  background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                  "&:hover": { background: "linear-gradient(195deg, #1A73E8, #115293)" },
                }}>
                <SendIcon sx={{ fontSize: 20 }} />
              </Button>
            </Box>
          </Card>
        </Grid>

        {/* File Upload */}
        <Grid item xs={12} lg={4}>
          <Card>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #66BB6A, #43A047)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(76,175,80,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">
                📄 File Upload
              </Typography>
            </Box>
            <Box p={3}>
              <Typography variant="body2" color="text.secondary" mb={2}>
                Upload PDF or Excel files for context processing
              </Typography>
              {uploadMsg.text && <Alert severity={uploadMsg.type} sx={{ mb: 2, borderRadius: 2 }}>{uploadMsg.text}</Alert>}
              <input type="file" ref={fileInputRef} hidden accept=".pdf,.xlsx,.xls" onChange={handleFileUpload} />
              <Button fullWidth startIcon={<UploadFileIcon />} onClick={() => fileInputRef.current?.click()}
                sx={{
                  py: 4, border: "2px dashed #d2d6da", borderRadius: 3, textTransform: "none",
                  color: "text.secondary", fontSize: 16, "&:hover": { borderColor: "#1A73E8", background: "rgba(26,115,232,.04)" },
                }}>
                Click to upload file
              </Button>
              <Box mt={2}>
                <Typography variant="caption" color="text.secondary">
                  Accepted: PDF, Excel (.xlsx, .xls)
                </Typography>
              </Box>

              <Divider sx={{ my: 3 }} />
              <Typography variant="body2" color="text.secondary" mb={1}>Session ID</Typography>
              <Chip label={sessionId} size="small" sx={{ fontSize: 11 }} />
              <Button size="small" sx={{ ml: 1, textTransform: "none" }}
                onClick={() => { setSessionId("session-" + Date.now()); setMessages([]); }}>
                New Session
              </Button>
            </Box>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
