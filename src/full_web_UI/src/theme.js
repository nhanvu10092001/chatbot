import { createTheme } from "@mui/material/styles";

const theme = createTheme({
  palette: {
    primary: { main: "#1A73E8", light: "#4791db", dark: "#115293" },
    secondary: { main: "#7B809A", light: "#9EA3B5", dark: "#545769" },
    success: { main: "#4CAF50" },
    warning: { main: "#fb8c00" },
    error: { main: "#F44335" },
    info: { main: "#1A73E8" },
    background: { default: "#f0f2f5", paper: "#ffffff" },
    text: { primary: "#344767", secondary: "#7B809A" },
  },
  typography: {
    fontFamily: '"Inter", "Roboto", "Helvetica", "Arial", sans-serif',
    h4: { fontWeight: 700 },
    h5: { fontWeight: 600 },
    h6: { fontWeight: 600 },
    button: { textTransform: "none", fontWeight: 600 },
  },
  shape: { borderRadius: 12 },
  components: {
    MuiCard: {
      styleOverrides: {
        root: {
          borderRadius: 16,
          boxShadow: "0 4px 24px 0 rgba(34,41,47,.1)",
          overflow: "visible",
        },
      },
    },
    MuiButton: {
      styleOverrides: {
        root: { borderRadius: 8, padding: "10px 24px" },
        containedPrimary: {
          background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
          "&:hover": { background: "linear-gradient(195deg, #1A73E8, #115293)" },
        },
      },
    },
    MuiTextField: {
      styleOverrides: { root: { "& .MuiOutlinedInput-root": { borderRadius: 8 } } },
    },
  },
});

export default theme;
