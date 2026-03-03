import { useState, useEffect } from "react";
import { Box, Grid, Card, Typography, Divider, Icon } from "@mui/material";
import PersonIcon from "@mui/icons-material/Person";
import SecurityIcon from "@mui/icons-material/Security";
import PeopleIcon from "@mui/icons-material/People";
import AccessTimeIcon from "@mui/icons-material/AccessTime";
import { useAuth } from "../context/AuthContext";
import { authApi } from "../api/authApi";

// Matches ComplexStatisticsCard from Material Dashboard
function StatCard({ color, icon, title, count, percentage }) {
  const gradients = {
    dark: "linear-gradient(195deg, #42424a, #191919)",
    info: "linear-gradient(195deg, #49a3f1, #1A73E8)",
    success: "linear-gradient(195deg, #66BB6A, #43A047)",
    primary: "linear-gradient(195deg, #EC407A, #D81B60)",
    warning: "linear-gradient(195deg, #FFA726, #FB8C00)",
  };

  const shadows = {
    dark: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(64,64,64,.4)",
    info: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
    success: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(76,175,80,.4)",
    primary: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(233,30,99,.4)",
    warning: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(255,152,0,.4)",
  };

  return (
    <Card>
      <Box display="flex" justifyContent="space-between" pt={1} px={2}>
        {/* Gradient Icon Box - floating above card */}
        <Box sx={{
          background: gradients[color] || gradients.info,
          boxShadow: shadows[color] || shadows.info,
          borderRadius: "0.75rem", display: "flex", justifyContent: "center", alignItems: "center",
          width: "5rem", height: "5rem", mt: -4,
        }}>
          {icon}
        </Box>
        <Box textAlign="right" lineHeight={1.25}>
          <Typography variant="button" fontWeight="light" color="text.secondary" sx={{ fontSize: 14 }}>
            {title}
          </Typography>
          <Typography variant="h4" fontWeight="bold">{count}</Typography>
        </Box>
      </Box>
      <Divider sx={{ my: 0 }} />
      <Box pb={2} px={2}>
        <Typography component="p" variant="button" color="text.secondary" display="flex" alignItems="center" sx={{ fontSize: 13 }}>
          <Typography component="span" variant="button" fontWeight="bold" color={percentage.color} sx={{ fontSize: 13 }}>
            {percentage.amount}
          </Typography>
          &nbsp;{percentage.label}
        </Typography>
      </Box>
    </Card>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [totalAccounts, setTotalAccounts] = useState(0);

  useEffect(() => {
    authApi.listAccounts().then((res) => setTotalAccounts(res.data.length)).catch(() => {});
  }, []);

  return (
    <Box py={3}>
      {/* Stat Cards */}
      <Grid container spacing={3}>
        <Grid item xs={12} md={6} lg={3}>
          <Box mb={1.5}>
            <StatCard color="dark"
              icon={<PersonIcon sx={{ color: "#fff", fontSize: 24 }} />}
              title="Logged in as" count={user?.username || "—"}
              percentage={{ color: "success.main", amount: "", label: `Role: ${user?.is_superuser ? "Admin" : "User"}` }} />
          </Box>
        </Grid>
        <Grid item xs={12} md={6} lg={3}>
          <Box mb={1.5}>
            <StatCard color="info"
              icon={<PeopleIcon sx={{ color: "#fff", fontSize: 24 }} />}
              title="Total Accounts" count={totalAccounts}
              percentage={{ color: "success.main", amount: "", label: "All registered accounts" }} />
          </Box>
        </Grid>
        <Grid item xs={12} md={6} lg={3}>
          <Box mb={1.5}>
            <StatCard color="success"
              icon={<SecurityIcon sx={{ color: "#fff", fontSize: 24 }} />}
              title="Status" count={user?.is_active ? "Active" : "Inactive"}
              percentage={{ color: "success.main", amount: "", label: "Account status" }} />
          </Box>
        </Grid>
        <Grid item xs={12} md={6} lg={3}>
          <Box mb={1.5}>
            <StatCard color="primary"
              icon={<AccessTimeIcon sx={{ color: "#fff", fontSize: 24 }} />}
              title="Member since"
              count={user?.created_at ? new Date(user.created_at).toLocaleDateString("vi-VN") : "—"}
              percentage={{ color: "text.secondary", amount: "", label: "Join date" }} />
          </Box>
        </Grid>
      </Grid>

      {/* Account Info Table */}
      <Box mt={4.5}>
        <Grid container spacing={3}>
          <Grid item xs={12}>
            <Card>
              <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
                sx={{
                  background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                  boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
                  borderRadius: 3,
                }}>
                <Typography variant="h6" color="#fff" fontWeight="medium">
                  Account Information
                </Typography>
              </Box>
              <Box pt={3} pb={2} px={3}>
                <Grid container spacing={2}>
                  {[
                    ["Username", user?.username],
                    ["Email", user?.email],
                    ["Full Name", user?.full_name || "—"],
                    ["Role", user?.is_superuser ? "Superuser / Admin" : "User"],
                    ["Status", user?.is_active ? "✅ Active" : "❌ Inactive"],
                    ["Last updated", user?.updated_at ? new Date(user.updated_at).toLocaleString("vi-VN") : "—"],
                  ].map(([label, value]) => (
                    <Grid item xs={12} sm={6} key={label}>
                      <Typography variant="caption" color="text.secondary" fontWeight="bold" textTransform="uppercase">
                        {label}
                      </Typography>
                      <Typography variant="body1" fontWeight={500} mb={1}>{value}</Typography>
                    </Grid>
                  ))}
                </Grid>
              </Box>
            </Card>
          </Grid>
        </Grid>
      </Box>
    </Box>
  );
}
