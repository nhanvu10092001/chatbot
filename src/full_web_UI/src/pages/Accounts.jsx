import { useState, useEffect } from "react";
import {
  Card, Typography, Box, Table, TableHead, TableRow, TableCell, TableBody,
  IconButton, Chip, Dialog, DialogTitle, DialogContent, DialogActions,
  TextField, Button, Alert, Tooltip, Avatar, Grid,
} from "@mui/material";
import EditIcon from "@mui/icons-material/Edit";
import DeleteIcon from "@mui/icons-material/Delete";
import PersonAddIcon from "@mui/icons-material/PersonAdd";
import { authApi } from "../api/authApi";
import { useAuth } from "../context/AuthContext";

export default function Accounts() {
  const { user: currentUser } = useAuth();
  const [accounts, setAccounts] = useState([]);
  const [error, setError] = useState("");
  const [editOpen, setEditOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [editData, setEditData] = useState({ id: null, email: "", full_name: "" });
  const [createData, setCreateData] = useState({ username: "", email: "", password: "", full_name: "" });

  const fetchAccounts = async () => {
    try {
      const res = await authApi.listAccounts();
      setAccounts(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load accounts");
    }
  };

  useEffect(() => { fetchAccounts(); }, []);

  const handleDelete = async (id) => {
    if (!window.confirm("Are you sure?")) return;
    try { await authApi.deleteAccount(id); fetchAccounts(); }
    catch (err) { setError(err.response?.data?.detail || "Delete failed"); }
  };

  const handleEdit = (acc) => {
    setEditData({ id: acc.id, email: acc.email, full_name: acc.full_name || "" });
    setEditOpen(true);
  };

  const handleEditSave = async () => {
    try { await authApi.updateAccount(editData.id, { email: editData.email, full_name: editData.full_name }); setEditOpen(false); fetchAccounts(); }
    catch (err) { setError(err.response?.data?.detail || "Update failed"); }
  };

  const handleCreate = async () => {
    try { await authApi.register(createData); setCreateOpen(false); setCreateData({ username: "", email: "", password: "", full_name: "" }); fetchAccounts(); }
    catch (err) { setError(err.response?.data?.detail || "Create failed"); }
  };

  return (
    <Box pt={6} pb={3}>
      {error && <Alert severity="error" onClose={() => setError("")} sx={{ mb: 2 }}>{error}</Alert>}

      <Grid container spacing={6}>
        <Grid item xs={12}>
          <Card>
            {/* Floating gradient header — matching Material Dashboard Tables */}
            <Box mx={2} mt={-4} py={4} px={2} display="flex" justifyContent="space-between" alignItems="center"
              sx={{
                background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">Accounts Table</Typography>
              <Button startIcon={<PersonAddIcon />} onClick={() => setCreateOpen(true)}
                sx={{ color: "#fff", border: "1px solid rgba(255,255,255,.5)", borderRadius: 2, px: 2, textTransform: "none",
                  "&:hover": { background: "rgba(255,255,255,.15)" } }}>
                New Account
              </Button>
            </Box>

            <Box pt={3} px={0}>
              <Table>
                <TableHead>
                  <TableRow>
                    {["Author", "Email", "Status", "Role", "Registered", "Actions"].map((h) => (
                      <TableCell key={h} sx={{ fontWeight: 700, color: "text.secondary", fontSize: 11,
                        textTransform: "uppercase", letterSpacing: 0.5, borderBottom: "none", py: 1.5, px: 3 }}>
                        {h}
                      </TableCell>
                    ))}
                  </TableRow>
                </TableHead>
                <TableBody>
                  {accounts.map((acc) => (
                    <TableRow key={acc.id} hover sx={{ "&:last-child td": { borderBottom: "none" } }}>
                      <TableCell sx={{ py: 1.5, px: 3 }}>
                        <Box display="flex" alignItems="center" gap={1.5}>
                          <Avatar sx={{ width: 36, height: 36, fontSize: 14,
                            background: "linear-gradient(195deg, #42424a, #191919)" }}>
                            {acc.username?.[0]?.toUpperCase()}
                          </Avatar>
                          <Box>
                            <Typography variant="button" fontWeight="medium" sx={{ fontSize: 14 }}>
                              {acc.username}
                            </Typography>
                            <Typography variant="caption" display="block" color="text.secondary">
                              {acc.full_name || "—"}
                            </Typography>
                          </Box>
                        </Box>
                      </TableCell>
                      <TableCell sx={{ py: 1.5, px: 3 }}>
                        <Typography variant="caption" color="text.secondary" fontSize={13}>{acc.email}</Typography>
                      </TableCell>
                      <TableCell sx={{ py: 1.5, px: 3 }}>
                        <Chip label={acc.is_active ? "Active" : "Inactive"} size="small"
                          sx={{
                            background: acc.is_active
                              ? "linear-gradient(195deg, #66BB6A, #43A047)"
                              : "linear-gradient(195deg, #bdbdbd, #9e9e9e)",
                            color: "#fff", fontWeight: 600, fontSize: 10, height: 22,
                          }} />
                      </TableCell>
                      <TableCell sx={{ py: 1.5, px: 3 }}>
                        <Typography variant="caption" fontWeight={600} fontSize={13}>
                          {acc.is_superuser ? "Admin" : "User"}
                        </Typography>
                      </TableCell>
                      <TableCell sx={{ py: 1.5, px: 3 }}>
                        <Typography variant="caption" color="text.secondary" fontSize={13}>
                          {acc.created_at ? new Date(acc.created_at).toLocaleDateString("vi-VN") : "—"}
                        </Typography>
                      </TableCell>
                      <TableCell sx={{ py: 1.5, px: 3 }}>
                        <Tooltip title="Edit"><IconButton size="small" onClick={() => handleEdit(acc)}>
                          <EditIcon fontSize="small" sx={{ color: "text.secondary" }} />
                        </IconButton></Tooltip>
                        {acc.id !== currentUser?.id && (
                          <Tooltip title="Delete"><IconButton size="small" onClick={() => handleDelete(acc.id)}>
                            <DeleteIcon fontSize="small" sx={{ color: "error.main" }} />
                          </IconButton></Tooltip>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  {accounts.length === 0 && (
                    <TableRow><TableCell colSpan={6} align="center" sx={{ py: 4, color: "text.secondary" }}>No accounts found</TableCell></TableRow>
                  )}
                </TableBody>
              </Table>
            </Box>
          </Card>
        </Grid>
      </Grid>

      {/* Edit Dialog */}
      <Dialog open={editOpen} onClose={() => setEditOpen(false)} maxWidth="sm" fullWidth PaperProps={{ sx: { borderRadius: 3 } }}>
        <DialogTitle fontWeight={600}>Edit Account</DialogTitle>
        <DialogContent sx={{ pt: "16px !important" }}>
          <TextField label="Email" fullWidth sx={{ mb: 2 }}
            value={editData.email} onChange={(e) => setEditData({ ...editData, email: e.target.value })} />
          <TextField label="Full Name" fullWidth
            value={editData.full_name} onChange={(e) => setEditData({ ...editData, full_name: e.target.value })} />
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={() => setEditOpen(false)} sx={{ color: "text.secondary" }}>Cancel</Button>
          <Button variant="contained" onClick={handleEditSave}
            sx={{ background: "linear-gradient(195deg, #49a3f1, #1A73E8)", borderRadius: 2 }}>Save</Button>
        </DialogActions>
      </Dialog>

      {/* Create Dialog */}
      <Dialog open={createOpen} onClose={() => setCreateOpen(false)} maxWidth="sm" fullWidth PaperProps={{ sx: { borderRadius: 3 } }}>
        <DialogTitle fontWeight={600}>Create New Account</DialogTitle>
        <DialogContent sx={{ pt: "16px !important" }}>
          <TextField label="Username" fullWidth required sx={{ mb: 2 }}
            value={createData.username} onChange={(e) => setCreateData({ ...createData, username: e.target.value })} />
          <TextField label="Email" type="email" fullWidth required sx={{ mb: 2 }}
            value={createData.email} onChange={(e) => setCreateData({ ...createData, email: e.target.value })} />
          <TextField label="Password" type="password" fullWidth required sx={{ mb: 2 }}
            value={createData.password} onChange={(e) => setCreateData({ ...createData, password: e.target.value })} />
          <TextField label="Full Name" fullWidth
            value={createData.full_name} onChange={(e) => setCreateData({ ...createData, full_name: e.target.value })} />
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={() => setCreateOpen(false)} sx={{ color: "text.secondary" }}>Cancel</Button>
          <Button variant="contained" onClick={handleCreate}
            sx={{ background: "linear-gradient(195deg, #49a3f1, #1A73E8)", borderRadius: 2 }}>Create</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
