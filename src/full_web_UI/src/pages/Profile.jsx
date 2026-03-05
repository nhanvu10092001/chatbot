import { useState, useEffect } from "react";
import {
  Card, Typography, Box, TextField, Button, Alert, Grid, Avatar, Divider,
  InputAdornment, IconButton,
} from "@mui/material";
import SaveIcon from "@mui/icons-material/Save";
import LockIcon from "@mui/icons-material/Lock";
import KeyIcon from "@mui/icons-material/Key";
import VisibilityIcon from "@mui/icons-material/Visibility";
import VisibilityOffIcon from "@mui/icons-material/VisibilityOff";
import { authApi } from "../api/authApi";
import { useAuth } from "../context/AuthContext";

export default function Profile() {
  const { user, fetchUser } = useAuth();
  const [profileForm, setProfileForm] = useState({ email: user?.email || "", full_name: user?.full_name || "" });
  const [passwordForm, setPasswordForm] = useState({ old_password: "", new_password: "" });
  const [profileMsg, setProfileMsg] = useState({ type: "", text: "" });
  const [passwordMsg, setPasswordMsg] = useState({ type: "", text: "" });
  const [loading, setLoading] = useState(false);

  // ── OpenAI API Key state ─────────────────────────────────────────────────
  const [apiKeyForm, setApiKeyForm] = useState({ openai_api_key: "" });
  const [apiKeyMsg, setApiKeyMsg] = useState({ type: "", text: "" });
  const [apiKeyMasked, setApiKeyMasked] = useState(null);
  const [hasApiKey, setHasApiKey] = useState(false);
  const [showKey, setShowKey] = useState(false);
  const [apiKeyLoading, setApiKeyLoading] = useState(false);

  useEffect(() => {
    authApi.getSettings().then((res) => {
      setApiKeyMasked(res.data.openai_api_key_masked);
      setHasApiKey(res.data.has_openai_key);
    }).catch(() => {});
  }, []);

  const handleProfileSave = async () => {
    setLoading(true); setProfileMsg({ type: "", text: "" });
    try {
      await authApi.updateAccount(user.id, profileForm);
      await fetchUser();
      setProfileMsg({ type: "success", text: "Profile updated!" });
    } catch (err) {
      setProfileMsg({ type: "error", text: err.response?.data?.detail || "Failed" });
    } finally { setLoading(false); }
  };

  const handlePasswordChange = async () => {
    setLoading(true); setPasswordMsg({ type: "", text: "" });
    try {
      await authApi.changePassword(user.id, passwordForm);
      setPasswordForm({ old_password: "", new_password: "" });
      setPasswordMsg({ type: "success", text: "Password changed!" });
    } catch (err) {
      setPasswordMsg({ type: "error", text: err.response?.data?.detail || "Failed" });
    } finally { setLoading(false); }
  };

  const handleApiKeySave = async () => {
    setApiKeyLoading(true); setApiKeyMsg({ type: "", text: "" });
    try {
      const res = await authApi.updateSettings({ openai_api_key: apiKeyForm.openai_api_key });
      setApiKeyMasked(res.data.openai_api_key_masked);
      setHasApiKey(res.data.has_openai_key);
      setApiKeyForm({ openai_api_key: "" });
      setApiKeyMsg({ type: "success", text: "API key saved successfully!" });
    } catch (err) {
      setApiKeyMsg({ type: "error", text: err.response?.data?.detail || "Failed to save API key" });
    } finally { setApiKeyLoading(false); }
  };

  const handleApiKeyRemove = async () => {
    setApiKeyLoading(true); setApiKeyMsg({ type: "", text: "" });
    try {
      await authApi.updateSettings({ openai_api_key: null });
      setApiKeyMasked(null);
      setHasApiKey(false);
      setApiKeyMsg({ type: "success", text: "API key removed." });
    } catch (err) {
      setApiKeyMsg({ type: "error", text: err.response?.data?.detail || "Failed" });
    } finally { setApiKeyLoading(false); }
  };

  return (
    <Box py={3}>
      <Grid container spacing={3}>
        {/* Profile Card */}
        <Grid item xs={12} md={4}>
          <Card sx={{ pt: 6, pb: 3, px: 3, textAlign: "center", position: "relative" }}>
            <Box sx={{ position: "absolute", top: -32, left: "50%", transform: "translateX(-50%)" }}>
              <Avatar sx={{
                width: 72, height: 72, fontSize: 28, fontWeight: 700, border: "3px solid #fff",
                background: "linear-gradient(195deg, #42424a, #191919)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(64,64,64,.4)",
              }}>
                {user?.username?.[0]?.toUpperCase()}
              </Avatar>
            </Box>
            <Typography variant="h5" fontWeight="bold" mt={2}>{user?.full_name || user?.username}</Typography>
            <Typography variant="button" color="text.secondary" fontWeight="regular">{user?.email}</Typography>
            <Divider sx={{ my: 2 }} />
            <Typography variant="caption" color="text.secondary">
              Member since {user?.created_at ? new Date(user.created_at).toLocaleDateString("vi-VN") : "—"}
            </Typography>
            <Box mt={1}>
              <Typography variant="caption" fontWeight="bold"
                sx={{ color: user?.is_superuser ? "#1A73E8" : "text.secondary" }}>
                {user?.is_superuser ? "⭐ Admin" : "User"}
              </Typography>
            </Box>

            {/* API key status badge */}
            <Divider sx={{ my: 2 }} />
            <Box display="flex" alignItems="center" justifyContent="center" gap={1}>
              <KeyIcon sx={{ fontSize: 16, color: hasApiKey ? "#4CAF50" : "#bdbdbd" }} />
              <Typography variant="caption" color={hasApiKey ? "success.main" : "text.disabled"} fontWeight="medium">
                {hasApiKey ? `OpenAI Key: ${apiKeyMasked}` : "No OpenAI API key set"}
              </Typography>
            </Box>
          </Card>
        </Grid>

        <Grid item xs={12} md={8}>
          {/* Edit Profile */}
          <Card sx={{ mb: 3 }}>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">Edit Profile</Typography>
            </Box>
            <Box p={3}>
              {profileMsg.text && <Alert severity={profileMsg.type} sx={{ mb: 2, borderRadius: 2 }}>{profileMsg.text}</Alert>}
              <TextField label="Email" fullWidth sx={{ mb: 2 }}
                value={profileForm.email} onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })} />
              <TextField label="Full Name" fullWidth sx={{ mb: 3 }}
                value={profileForm.full_name} onChange={(e) => setProfileForm({ ...profileForm, full_name: e.target.value })} />
              <Button onClick={handleProfileSave} startIcon={<SaveIcon />} disabled={loading}
                sx={{
                  color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                  background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                  boxShadow: "0 3px 3px 0 rgba(26,115,232,.15), 0 3px 1px -2px rgba(26,115,232,.2), 0 1px 5px 0 rgba(26,115,232,.15)",
                  "&:hover": { background: "linear-gradient(195deg, #1A73E8, #115293)" },
                }}>
                Save Changes
              </Button>
            </Box>
          </Card>

          {/* OpenAI API Key */}
          <Card sx={{ mb: 3 }}>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #66BB6A, #43A047)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(76,175,80,.4)",
                borderRadius: 3,
                display: "flex", alignItems: "center", gap: 1,
              }}>
              <KeyIcon sx={{ color: "#fff", fontSize: 20 }} />
              <Typography variant="h6" color="#fff" fontWeight="medium">OpenAI API Key</Typography>
            </Box>
            <Box p={3}>
              {apiKeyMsg.text && <Alert severity={apiKeyMsg.type} sx={{ mb: 2, borderRadius: 2 }}>{apiKeyMsg.text}</Alert>}

              {hasApiKey && (
                <Box sx={{ mb: 2, p: 1.5, borderRadius: 2, bgcolor: "action.hover", display: "flex", alignItems: "center", gap: 1 }}>
                  <KeyIcon sx={{ fontSize: 16, color: "success.main" }} />
                  <Typography variant="body2" color="success.main" fontWeight="medium">
                    Current key: <strong>{apiKeyMasked}</strong>
                  </Typography>
                </Box>
              )}

              <TextField
                label={hasApiKey ? "New API Key (leave blank to keep current)" : "Enter your OpenAI API key (sk-...)"}
                fullWidth
                type={showKey ? "text" : "password"}
                sx={{ mb: 3 }}
                value={apiKeyForm.openai_api_key}
                onChange={(e) => setApiKeyForm({ openai_api_key: e.target.value })}
                placeholder="sk-proj-..."
                InputProps={{
                  endAdornment: (
                    <InputAdornment position="end">
                      <IconButton onClick={() => setShowKey(!showKey)} edge="end">
                        {showKey ? <VisibilityOffIcon /> : <VisibilityIcon />}
                      </IconButton>
                    </InputAdornment>
                  ),
                }}
              />

              <Box display="flex" gap={2}>
                <Button
                  onClick={handleApiKeySave}
                  startIcon={<SaveIcon />}
                  disabled={apiKeyLoading || !apiKeyForm.openai_api_key.trim()}
                  sx={{
                    color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                    background: "linear-gradient(195deg, #66BB6A, #43A047)",
                    boxShadow: "0 3px 3px 0 rgba(76,175,80,.15), 0 3px 1px -2px rgba(76,175,80,.2), 0 1px 5px 0 rgba(76,175,80,.15)",
                    "&:hover": { background: "linear-gradient(195deg, #43A047, #2E7D32)" },
                  }}>
                  Save Key
                </Button>
                {hasApiKey && (
                  <Button
                    onClick={handleApiKeyRemove}
                    disabled={apiKeyLoading}
                    variant="outlined"
                    color="error"
                    sx={{ borderRadius: 2, fontWeight: 600 }}>
                    Remove Key
                  </Button>
                )}
              </Box>
            </Box>
          </Card>

          {/* Change Password */}
          <Card>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #FFA726, #FB8C00)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(255,152,0,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">Change Password</Typography>
            </Box>
            <Box p={3}>
              {passwordMsg.text && <Alert severity={passwordMsg.type} sx={{ mb: 2, borderRadius: 2 }}>{passwordMsg.text}</Alert>}
              <TextField label="Current Password" type="password" fullWidth sx={{ mb: 2 }}
                value={passwordForm.old_password}
                onChange={(e) => setPasswordForm({ ...passwordForm, old_password: e.target.value })} />
              <TextField label="New Password" type="password" fullWidth sx={{ mb: 3 }}
                value={passwordForm.new_password}
                onChange={(e) => setPasswordForm({ ...passwordForm, new_password: e.target.value })} />
              <Button onClick={handlePasswordChange} startIcon={<LockIcon />} disabled={loading}
                sx={{
                  color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                  background: "linear-gradient(195deg, #FFA726, #FB8C00)",
                  boxShadow: "0 3px 3px 0 rgba(255,152,0,.15), 0 3px 1px -2px rgba(255,152,0,.2), 0 1px 5px 0 rgba(255,152,0,.15)",
                  "&:hover": { background: "linear-gradient(195deg, #FB8C00, #EF6C00)" },
                }}>
                Change Password
              </Button>
            </Box>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
