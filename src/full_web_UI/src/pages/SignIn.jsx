import { useState } from "react";
import { useNavigate, Link as RouterLink } from "react-router-dom";
import {
  Box, Card, TextField, Typography, Alert, Switch, Grid, Button,
} from "@mui/material";
import FacebookIcon from "@mui/icons-material/Facebook";
import GitHubIcon from "@mui/icons-material/GitHub";
import GoogleIcon from "@mui/icons-material/Google";
import { useAuth } from "../context/AuthContext";

const bgImage = "https://images.unsplash.com/photo-1497294815431-9365093b7331?auto=format&fit=crop&w=1920&q=80";

export default function SignIn() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(form.username, form.password);
      navigate("/dashboard");
    } catch (err) {
      setError(err.response?.data?.detail || "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      {/* Full-screen background image with dark gradient overlay */}
      <Box sx={{
        position: "fixed", top: 0, left: 0, width: "100vw", height: "100vh", zIndex: 0,
        backgroundImage: `linear-gradient(rgba(0,0,0,0.6), rgba(0,0,0,0.6)), url(${bgImage})`,
        backgroundSize: "cover", backgroundPosition: "center", backgroundRepeat: "no-repeat",
      }} />

      {/* Centered card */}
      <Box sx={{
        position: "relative", zIndex: 1,
        width: "100%", minHeight: "100vh",
        display: "flex", alignItems: "center", justifyContent: "center",
        px: 1,
      }}>
        <Card sx={{
          width: "100%", maxWidth: 420, overflow: "visible",
          borderRadius: 3,
          boxShadow: "0 20px 27px 0 rgba(0,0,0,.05)",
        }}>
          {/* Floating gradient header — overlaps card top */}
          <Box sx={{
            mx: 2, mt: -3, p: 2, mb: 1,
            textAlign: "center", borderRadius: 3,
            background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
            boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
          }}>
            <Typography variant="h4" fontWeight="medium" color="#fff" mt={1}>
              Sign in
            </Typography>
            <Grid container spacing={3} justifyContent="center" sx={{ mt: 1, mb: 2 }}>
              {[FacebookIcon, GitHubIcon, GoogleIcon].map((SocialIcon, i) => (
                <Grid item xs={2} key={i}>
                  <Typography component="a" href="#" variant="body1" sx={{ color: "#fff" }}>
                    <SocialIcon />
                  </Typography>
                </Grid>
              ))}
            </Grid>
          </Box>

          {/* Form */}
          <Box component="form" onSubmit={handleSubmit} sx={{ pt: 4, pb: 3, px: 3 }}>
            {error && <Alert severity="error" sx={{ mb: 2, borderRadius: 2 }}>{error}</Alert>}

            <Box mb={2}>
              <TextField label="Username" variant="outlined" fullWidth
                value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
            </Box>
            <Box mb={2}>
              <TextField label="Password" type="password" variant="outlined" fullWidth
                value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </Box>

            <Box display="flex" alignItems="center" ml={-1}>
              <Switch checked={rememberMe} onChange={() => setRememberMe(!rememberMe)} />
              <Typography variant="button" fontWeight="regular" color="text.secondary"
                onClick={() => setRememberMe(!rememberMe)}
                sx={{ cursor: "pointer", userSelect: "none", ml: -1 }}>
                &nbsp;&nbsp;Remember me
              </Typography>
            </Box>

            <Box mt={4} mb={1}>
              <Button type="submit" fullWidth disabled={loading}
                sx={{
                  py: 1.5, color: "#fff", fontWeight: 700, fontSize: 12,
                  background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                  boxShadow: "0 3px 3px 0 rgba(26,115,232,.15), 0 3px 1px -2px rgba(26,115,232,.2), 0 1px 5px 0 rgba(26,115,232,.15)",
                  "&:hover": {
                    background: "linear-gradient(195deg, #1A73E8, #115293)",
                    boxShadow: "0 14px 26px -12px rgba(26,115,232,.42), 0 4px 23px 0 rgba(0,0,0,.12), 0 8px 10px -5px rgba(26,115,232,.2)",
                  },
                  borderRadius: 2, textTransform: "uppercase", letterSpacing: 1,
                }}>
                {loading ? "Signing in..." : "sign in"}
              </Button>
            </Box>

            <Box mt={3} mb={1} textAlign="center">
              <Typography variant="button" color="text.secondary" fontWeight="regular">
                Don&apos;t have an account?{" "}
                <Typography component={RouterLink} to="/sign-up" variant="button" color="#1A73E8"
                  fontWeight="medium" sx={{ textDecoration: "none", cursor: "pointer" }}>
                  Sign up
                </Typography>
              </Typography>
            </Box>
          </Box>
        </Card>
      </Box>
    </>
  );
}
