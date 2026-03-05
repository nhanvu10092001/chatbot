import { useState, useRef, useCallback } from "react";
import { Outlet, useNavigate, useLocation, NavLink } from "react-router-dom";
import {
  Box, Drawer, List, ListItem, ListItemButton, ListItemIcon, ListItemText,
  AppBar, Toolbar, Typography, IconButton, Avatar, Menu, MenuItem,
  Divider, useMediaQuery, useTheme, Breadcrumbs, InputBase, Badge, Tooltip,
} from "@mui/material";
import DashboardIcon from "@mui/icons-material/Dashboard";
import PeopleIcon from "@mui/icons-material/People";
import PersonIcon from "@mui/icons-material/Person";
import SmartToyIcon from "@mui/icons-material/SmartToy";
import ImageIcon from "@mui/icons-material/Image";
import MenuIcon from "@mui/icons-material/Menu";
import LogoutIcon from "@mui/icons-material/Logout";
import SearchIcon from "@mui/icons-material/Search";
import NotificationsIcon from "@mui/icons-material/Notifications";
import SettingsIcon from "@mui/icons-material/Settings";
import HomeIcon from "@mui/icons-material/Home";
import { useAuth } from "../../context/AuthContext";

const DRAWER_WIDTH = 274;
const HOVER_EDGE = 16; // px from the left edge to trigger sidebar open

const menuItems = [
  { text: "Dashboard", icon: <DashboardIcon />, path: "/dashboard", key: "dashboard" },
  { text: "Accounts", icon: <PeopleIcon />, path: "/accounts", key: "accounts" },
  { text: "Profile", icon: <PersonIcon />, path: "/profile", key: "profile" },
  { type: "divider" },
  { text: "Chatbot App", icon: <SmartToyIcon />, path: "/chatbot", key: "chatbot" },
  { text: "Image App", icon: <ImageIcon />, path: "/image", key: "image" },
];

export default function DashboardLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("xl"));
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [anchorEl, setAnchorEl] = useState(null);
  const closeTimerRef = useRef(null);

  const currentPage = menuItems.find((i) => location.pathname.startsWith(i.path))?.text || "Dashboard";
  const isChatbot = location.pathname.startsWith("/chatbot");

  // Clear any pending close timer
  const cancelClose = useCallback(() => {
    if (closeTimerRef.current) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  }, []);

  // Schedule closing the sidebar with a small delay (so fast mouse moves don't flicker)
  const scheduleClose = useCallback(() => {
    cancelClose();
    closeTimerRef.current = setTimeout(() => {
      setSidebarOpen(false);
    }, 300);
  }, [cancelClose]);

  const handleDrawerMouseEnter = () => {
    cancelClose();
    setSidebarOpen(true);
  };

  const handleDrawerMouseLeave = () => {
    scheduleClose();
  };

  const drawerContent = (
    <Box
      sx={{
        height: "100%", display: "flex", flexDirection: "column",
        background: "linear-gradient(195deg, #42424a, #191919)",
        color: "#fff",
      }}
      onMouseEnter={handleDrawerMouseEnter}
      onMouseLeave={handleDrawerMouseLeave}
    >
      {/* Brand */}
      <Box sx={{ pt: 3, pb: 1, px: 4, textAlign: "center" }}>
        <Box component={NavLink} to="/" sx={{ display: "flex", alignItems: "center", textDecoration: "none", gap: 1 }}>
          <Box sx={{ width: 32, height: 32, borderRadius: "50%",
            background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
            display: "flex", alignItems: "center", justifyContent: "center" }}>
            <Typography sx={{ color: "#fff", fontWeight: 700, fontSize: 14 }}>F</Typography>
          </Box>
          <Typography variant="button" fontWeight="medium" color="#fff" sx={{ letterSpacing: 1 }}>
             Dashboard
          </Typography>
        </Box>
      </Box>

      <Divider light sx={{ background: "rgba(255,255,255,.2)", mx: 2 }} />

      {/* Nav Items */}
      <List sx={{ flex: 1, px: 2, py: 1 }}>
        {menuItems.map((item, idx) => {
          if (item.type === "divider") {
            return <Divider key={`divider-${idx}`} light sx={{ background: "rgba(255,255,255,.2)", my: 1, mx: 1 }} />;
          }
          const isActive = location.pathname.startsWith(item.path);
          return (
            <ListItem key={item.key} disablePadding sx={{ mb: 0.3 }}>
              <ListItemButton
                component={NavLink} to={item.path}
                onClick={() => setSidebarOpen(false)}
                sx={{
                  borderRadius: 2, py: 1.2, px: 2,
                  ...(isActive
                    ? {
                        background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                        boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
                        "&:hover": { background: "linear-gradient(195deg, #49a3f1, #1A73E8)" },
                      }
                    : {
                        "&:hover": { background: "rgba(255,255,255,.1)" },
                      }),
                }}
              >
                <ListItemIcon sx={{ minWidth: 36, color: "#fff" }}>{item.icon}</ListItemIcon>
                <ListItemText primary={item.text}
                  primaryTypographyProps={{ fontSize: 14, fontWeight: isActive ? 600 : 400, color: "#fff" }} />
              </ListItemButton>
            </ListItem>
          );
        })}
      </List>
    </Box>
  );

  return (
    <Box sx={{ display: "flex", height: "100vh", background: "#f0f2f5", overflow: "hidden" }}>
      {/* Invisible hover trigger zone at the left edge */}
      {!sidebarOpen && (
        <Box
          onMouseEnter={handleDrawerMouseEnter}
          sx={{
            position: "fixed", left: 0, top: 0, width: HOVER_EDGE, height: "100vh",
            zIndex: 1300, cursor: "pointer",
          }}
        />
      )}

      {/* Sidebar - overlay drawer */}
      <Drawer
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        variant="temporary"
        ModalProps={{
          keepMounted: true,
          // Make the backdrop transparent so hover-out works naturally
          slotProps: { backdrop: { sx: { backgroundColor: "transparent" } } },
        }}
        sx={{
          "& .MuiDrawer-paper": {
            width: DRAWER_WIDTH,
            border: "none",
            ...(isMobile ? {} : {
              m: 2,
              borderRadius: 3,
              height: "calc(100vh - 32px)",
              boxShadow: "0 10px 30px -12px rgba(0,0,0,.42), 0 4px 25px 0 rgba(0,0,0,.12), 0 8px 10px -5px rgba(0,0,0,.2)",
            }),
          },
        }}
      >
        {drawerContent}
      </Drawer>

      {/* Main content */}
      <Box sx={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0 }}>
        {/* Navbar */}
        <AppBar position="sticky" elevation={0}
          sx={{
            background: "rgba(255,255,255,.8)", backdropFilter: "saturate(200%) blur(30px)",
            boxShadow: "none", borderRadius: 3, mx: 0, mt: 1, px: 2,
            position: "relative",
          }}>
          <Toolbar sx={{ justifyContent: "space-between", minHeight: "56px !important" }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
              <Tooltip title="Menu">
                <IconButton onClick={() => setSidebarOpen(true)} size="small" sx={{ mr: 0.5 }}>
                  <MenuIcon fontSize="small" />
                </IconButton>
              </Tooltip>
              <Box>
                <Breadcrumbs sx={{ "& .MuiBreadcrumbs-separator": { mx: 0.5 } }}>
                  <Typography component={NavLink} to="/dashboard"
                    sx={{ display: "flex", alignItems: "center", color: "text.secondary", textDecoration: "none", fontSize: 14 }}>
                    <HomeIcon sx={{ fontSize: 18, mr: 0.3 }} />
                  </Typography>
                  <Typography variant="body2" color="text.primary" fontWeight={600} sx={{ fontSize: 14 }}>
                    {currentPage}
                  </Typography>
                </Breadcrumbs>
                <Typography variant="h6" color="text.primary" fontWeight="bold" sx={{ fontSize: 16 }}>
                  {currentPage}
                </Typography>
              </Box>
            </Box>

            <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
              <Box sx={{
                display: "flex", alignItems: "center", border: "1px solid #d2d6da",
                borderRadius: 2, px: 1.5, py: 0.3, mr: 1,
              }}>
                <SearchIcon sx={{ fontSize: 18, color: "text.secondary", mr: 0.5 }} />
                <InputBase placeholder="Search" sx={{ fontSize: 14 }} />
              </Box>
              <IconButton size="small" onClick={(e) => setAnchorEl(e.currentTarget)}>
                <Avatar sx={{ width: 28, height: 28, bgcolor: "transparent" }}>
                  <PersonIcon sx={{ color: "text.secondary", fontSize: 20 }} />
                </Avatar>
              </IconButton>
              <IconButton size="small">
                <SettingsIcon sx={{ fontSize: 20, color: "text.secondary" }} />
              </IconButton>
              <IconButton size="small">
                <Badge badgeContent={1} color="error" sx={{ "& .MuiBadge-badge": { fontSize: 9, height: 16, minWidth: 16 } }}>
                  <NotificationsIcon sx={{ fontSize: 20, color: "text.secondary" }} />
                </Badge>
              </IconButton>
            </Box>

            <Menu anchorEl={anchorEl} open={Boolean(anchorEl)} onClose={() => setAnchorEl(null)}
              transformOrigin={{ vertical: "top", horizontal: "right" }}
              anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
              PaperProps={{ sx: { borderRadius: 2, minWidth: 180, mt: 1 } }}>
              <Box px={2} py={1}>
                <Typography variant="body2" fontWeight={600}>{user?.username}</Typography>
                <Typography variant="caption" color="text.secondary">{user?.email}</Typography>
              </Box>
              <Divider />
              <MenuItem onClick={() => { setAnchorEl(null); navigate("/profile"); }}>
                <PersonIcon sx={{ mr: 1, fontSize: 18 }} /> Profile
              </MenuItem>
              <MenuItem onClick={() => { setAnchorEl(null); logout(); navigate("/sign-in"); }}>
                <LogoutIcon sx={{ mr: 1, fontSize: 18 }} /> Logout
              </MenuItem>
            </Menu>
          </Toolbar>
        </AppBar>

        {/* Page Content */}
        <Box sx={{ flex: 1, p: isChatbot ? 1 : 3, pt: isChatbot ? 1 : 2, display: "flex", flexDirection: "column", minHeight: 0, overflow: "hidden" }}>
          <Outlet />
        </Box>

        {/* Footer — hidden on chatbot page to maximize space */}
        {!isChatbot && (
          <Box sx={{ py: 2, px: 3, textAlign: "center" }}>
            <Typography variant="caption" color="text.secondary">
              © {new Date().getFullYear()}  — Made with ❤️
            </Typography>
          </Box>
        )}
      </Box>
    </Box>
  );
}
