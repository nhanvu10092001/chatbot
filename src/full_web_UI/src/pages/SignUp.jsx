import { useState } from "react";
import { useNavigate, Link as RouterLink } from "react-router-dom";
import {
  Box, Card, TextField, Typography, Alert, Checkbox, Grid, Button,
} from "@mui/material";
import { useAuth } from "../context/AuthContext";

export default function SignUp() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", email: "", password: "", full_name: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [agreed, setAgreed] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await register(form);
      navigate("/sign-in");
    } catch (err) {
      setError(err.response?.data?.detail || "Registration failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box sx={{
      position: "relative", width: "100%", minHeight: "100vh",
      backgroundImage: "linear-gradient(rgba(0,0,0,0.4), rgba(0,0,0,0.4)), url(https://images.unsplash.com/photo-1531512073830-ba890ca4eba2?auto=format&fit=crop&w=1920&q=80)",
      backgroundSize: "cover", backgroundPosition: "center",
    }}>
      <Box sx={{ px: 1, width: "100%", minHeight: "100vh", mx: "auto", position: "relative", zIndex: 1,
        display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Box sx={{ width: "100%", maxWidth: 420, mx: 2 }}>
          <Card>
            {/* Gradient Header */}
            <Box sx={{
              mx: 2, mt: -3, p: 3, mb: 1, textAlign: "center", borderRadius: 3,
              background: "linear-gradient(195deg, #66BB6A, #43A047)",
              boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(76,175,80,.4)",
            }}>
              <Typography variant="h4" fontWeight="medium" color="#fff" mt={1}>
                Join us today
              </Typography>
              <Typography display="block" variant="button" color="rgba(255,255,255,.8)" my={1}>
                Enter your details to register
              </Typography>
            </Box>

            {/* Form */}
            <Box component="form" onSubmit={handleSubmit} sx={{ pt: 4, pb: 3, px: 3 }}>
              {error && <Alert severity="error" sx={{ mb: 2, borderRadius: 2 }}>{error}</Alert>}
              <Box mb={2}>
                <TextField label="Full Name" variant="standard" fullWidth
                  value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
              </Box>
              <Box mb={2}>
                <TextField label="Username" variant="standard" fullWidth required
                  value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
              </Box>
              <Box mb={2}>
                <TextField label="Email" type="email" variant="standard" fullWidth required
                  value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </Box>
              <Box mb={2}>
                <TextField label="Password" type="password" variant="standard" fullWidth required
                  value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
              </Box>
              <Box display="flex" alignItems="center" ml={-1}>
                <Checkbox checked={agreed} onChange={() => setAgreed(!agreed)} />
                <Typography variant="button" fontWeight="regular" color="text.secondary"
                  sx={{ cursor: "pointer", userSelect: "none", ml: -1 }}>
                  &nbsp;&nbsp;I agree the&nbsp;
                </Typography>
                <Typography component="a" href="#" variant="button" fontWeight="bold" color="#1A73E8"
                  sx={{ textDecoration: "none" }}>
                  Terms and Conditions
                </Typography>
              </Box>
              <Box mt={4} mb={1}>
                <Button type="submit" fullWidth disabled={loading || !agreed}
                  sx={{
                    py: 1.5, color: "#fff", fontWeight: 600, fontSize: 14,
                    background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                    boxShadow: "0 3px 3px 0 rgba(26,115,232,.15), 0 3px 1px -2px rgba(26,115,232,.2), 0 1px 5px 0 rgba(26,115,232,.15)",
                    "&:hover": { background: "linear-gradient(195deg, #1A73E8, #115293)" },
                    borderRadius: 2, textTransform: "uppercase", letterSpacing: 0.5,
                  }}>
                  {loading ? "Creating account..." : "sign up"}
                </Button>
              </Box>
              <Box mt={3} mb={1} textAlign="center">
                <Typography variant="button" color="text.secondary">
                  Already have an account?{" "}
                  <Typography component={RouterLink} to="/sign-in" variant="button" color="#1A73E8"
                    fontWeight="medium" sx={{ textDecoration: "none" }}>
                    Sign In
                  </Typography>
                </Typography>
              </Box>
            </Box>
          </Card>
        </Box>
      </Box>
    </Box>
  );
}
