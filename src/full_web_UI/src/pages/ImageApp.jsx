import { useState, useRef, useEffect } from "react";
import {
  Box, Card, Typography, TextField, Button, Grid, Alert, Tabs, Tab,
  CircularProgress, Table, TableHead, TableRow, TableCell, TableBody,
  Paper, Chip, Avatar, IconButton, Tooltip,
} from "@mui/material";
import UploadIcon from "@mui/icons-material/CloudUpload";
import ImageSearchIcon from "@mui/icons-material/ImageSearch";
import DescriptionIcon from "@mui/icons-material/Description";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import ImageIcon from "@mui/icons-material/Image";
import RefreshIcon from "@mui/icons-material/Refresh";
import api from "../api/authApi";

export default function ImageApp() {
  const [uploadMsg, setUploadMsg] = useState({ type: "", text: "" });
  const [ocrForm, setOcrForm] = useState({ image_url: "", image_id: "", language: "vi" });
  const [ocrResult, setOcrResult] = useState(null);
  const [ocrResultId, setOcrResultId] = useState("");
  const [ocrType, setOcrType] = useState("receipt");
  const [loading, setLoading] = useState(false);
  const [resultData, setResultData] = useState(null);
  const [images, setImages] = useState([]);
  const [imagesTotal, setImagesTotal] = useState(0);
  const [imagesLoading, setImagesLoading] = useState(false);
  const [blurId, setBlurId] = useState("");
  const [blurSync, setBlurSync] = useState(false);
  const [blurResult, setBlurResult] = useState(null);
  const [blurLoading, setBlurLoading] = useState(false);
  const [blurImageUrl, setBlurImageUrl] = useState(null);
  const fileInputRef = useRef(null);

  // Fetch uploaded images
  const fetchImages = async () => {
    setImagesLoading(true);
    try {
      const res = await api.get("/io/list_images?limit=20");
      setImages(res.data.images || []);
      setImagesTotal(res.data.total || 0);
    } catch {
      setImages([]);
    } finally {
      setImagesLoading(false);
    }
  };

  useEffect(() => { fetchImages(); }, []);

  // Extract image name from s3_path
  const getImageName = (img) => {
    if (img.file_name) return img.file_name;
    if (img.original_name) return img.original_name;
    if (img.s3_path) return img.s3_path.split("/").pop();
    return img.image_id || "—";
  };

  // Upload image
  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadMsg({ type: "", text: "" });
    const formData = new FormData();
    formData.append("file", file);
    try {
      const res = await api.post("/io/upload_file", formData);
      setUploadMsg({ type: "success", text: `Uploaded! Image ID: ${res.data.image_id}` });
      fetchImages(); // Refresh list
    } catch (err) {
      setUploadMsg({ type: "error", text: err.response?.data?.detail || "Upload failed" });
    }
  };

  // Copy image ID to clipboard
  const copyId = (id) => {
    navigator.clipboard.writeText(id);
  };

  // Send OCR
  const handleOCR = async () => {
    setLoading(true); setOcrResult(null);
    const endpoint = ocrType === "receipt" ? "/ocr/receipt_invoice_ocr/" : "/ocr/dl_ocr/";
    const payload = {};
    if (ocrForm.image_url) payload.image_url = ocrForm.image_url;
    if (ocrForm.image_id) payload.image_id = ocrForm.image_id;
    if (ocrType === "receipt") payload.language = ocrForm.language;
    try {
      const res = await api.post(endpoint, payload);
      setOcrResult({ type: "success", text: `Sent! Image ID: ${res.data.image_id}` });
      setOcrResultId(res.data.image_id);
    } catch (err) {
      setOcrResult({ type: "error", text: err.response?.data?.detail || "OCR failed" });
    } finally { setLoading(false); }
  };

  // Get OCR result
  const handleGetResult = async () => {
    if (!ocrResultId) return;
    setLoading(true); setResultData(null);
    const endpoint = ocrType === "receipt" ? `/ocr/get_re_inv_ocr/${ocrResultId}` : `/ocr/get_dl_ocr/${ocrResultId}`;
    try {
      const res = await api.get(endpoint);
      setResultData(res.data);
    } catch (err) {
      setResultData({ error: err.response?.data?.detail || "Not ready yet" });
    } finally { setLoading(false); }
  };

  // Send for blur
  const handleBlur = async () => {
    if (!blurId) return;
    setBlurLoading(true); setBlurResult(null); setBlurImageUrl(null);
    try {
      const res = await api.post("/img_blur/image_blur/", { image_id: blurId, syn: blurSync });
      if (blurSync && res.data) {
        setBlurResult({ type: "success", text: "Blur completed!" });
      } else {
        setBlurResult({ type: "success", text: "Image sent for blurring" });
      }
    } catch (err) {
      setBlurResult({ type: "error", text: err.response?.data?.detail || "Blur failed" });
    } finally { setBlurLoading(false); }
  };

  // Get blurred image
  const handleGetBlur = async () => {
    if (!blurId) return;
    setBlurLoading(true);
    try {
      const res = await api.get(`/img_blur/get_blur_image/${blurId}`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      setBlurImageUrl(url);
      setBlurResult({ type: "success", text: "Blurred image loaded!" });
    } catch (err) {
      setBlurResult({ type: "error", text: err.response?.data?.detail || "Not ready yet" });
    } finally { setBlurLoading(false); }
  };

  return (
    <Box pt={6} pb={3}>
      <Grid container spacing={6}>
        {/* Upload Card */}
        <Grid item xs={12} md={4}>
          <Card>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #EC407A, #D81B60)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(233,30,99,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">
                📷 Image Upload
              </Typography>
            </Box>
            <Box p={3}>
              <Typography variant="body2" color="text.secondary" mb={2}>
                Upload an image to S3 for processing
              </Typography>
              {uploadMsg.text && <Alert severity={uploadMsg.type} sx={{ mb: 2, borderRadius: 2 }}>{uploadMsg.text}</Alert>}
              <input type="file" ref={fileInputRef} hidden accept="image/*" onChange={handleUpload} />
              <Button fullWidth startIcon={<UploadIcon />} onClick={() => fileInputRef.current?.click()}
                sx={{
                  py: 4, border: "2px dashed #d2d6da", borderRadius: 3, textTransform: "none",
                  color: "text.secondary", fontSize: 16,
                  "&:hover": { borderColor: "#D81B60", background: "rgba(233,30,99,.04)" },
                }}>
                Click to upload image
              </Button>
            </Box>
          </Card>
        </Grid>

        {/* OCR Card */}
        <Grid item xs={12} md={8}>
          <Card>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(26,115,232,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">
                🔍 OCR Processing
              </Typography>
            </Box>
            <Box p={3}>
              <Tabs value={ocrType} onChange={(_, v) => setOcrType(v)} sx={{ mb: 3 }}>
                <Tab value="receipt" icon={<DescriptionIcon />} iconPosition="start" label="Receipt/Invoice OCR"
                  sx={{ textTransform: "none", fontWeight: 600 }} />
                <Tab value="dl" icon={<ImageSearchIcon />} iconPosition="start" label="DL OCR"
                  sx={{ textTransform: "none", fontWeight: 600 }} />
              </Tabs>

              {ocrResult && <Alert severity={ocrResult.type} sx={{ mb: 2, borderRadius: 2 }}>{ocrResult.text}</Alert>}

              <Grid container spacing={2} mb={2}>
                <Grid item xs={12} sm={5}>
                  <TextField label="Image URL" fullWidth size="small"
                    value={ocrForm.image_url} onChange={(e) => setOcrForm({ ...ocrForm, image_url: e.target.value, image_id: "" })} />
                </Grid>
                <Grid item xs={12} sm={1} sx={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
                  <Typography variant="caption" color="text.secondary">OR</Typography>
                </Grid>
                <Grid item xs={12} sm={4}>
                  <TextField label="Image ID" fullWidth size="small"
                    value={ocrForm.image_id} onChange={(e) => setOcrForm({ ...ocrForm, image_id: e.target.value, image_url: "" })} />
                </Grid>
                {ocrType === "receipt" && (
                  <Grid item xs={12} sm={2}>
                    <TextField label="Language" fullWidth size="small"
                      value={ocrForm.language} onChange={(e) => setOcrForm({ ...ocrForm, language: e.target.value })} />
                  </Grid>
                )}
              </Grid>

              <Box display="flex" gap={1}>
                <Button onClick={handleOCR} disabled={loading || (!ocrForm.image_url && !ocrForm.image_id)}
                  sx={{
                    color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                    background: "linear-gradient(195deg, #49a3f1, #1A73E8)",
                    "&:hover": { background: "linear-gradient(195deg, #1A73E8, #115293)" },
                  }}>
                  {loading ? <CircularProgress size={18} sx={{ color: "#fff" }} /> : "Send for OCR"}
                </Button>
                {ocrResultId && (
                  <Button onClick={handleGetResult} disabled={loading}
                    sx={{
                      color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                      background: "linear-gradient(195deg, #66BB6A, #43A047)",
                      "&:hover": { background: "linear-gradient(195deg, #43A047, #2E7D32)" },
                    }}>
                    Get Result
                  </Button>
                )}
              </Box>

              {resultData && (
                <Box mt={3}>
                  <Typography variant="h6" fontWeight="bold" mb={1}>OCR Result</Typography>
                  <Paper variant="outlined" sx={{ p: 2, borderRadius: 2, maxHeight: 300, overflowY: "auto" }}>
                    <pre style={{ margin: 0, fontSize: 12, whiteSpace: "pre-wrap" }}>
                      {typeof resultData === "string" ? resultData : JSON.stringify(resultData, null, 2)}
                    </pre>
                  </Paper>
                </Box>
              )}
            </Box>
          </Card>
        </Grid>

        {/* Image Blur Card */}
        <Grid item xs={12} md={6}>
          <Card>
            <Box mx={2} mt={-4} py={4} px={2} borderRadius={3}
              sx={{
                background: "linear-gradient(195deg, #FFA726, #FB8C00)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(255,152,0,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">
                🔲 Image Blurring
              </Typography>
            </Box>
            <Box p={3}>
              <Typography variant="body2" color="text.secondary" mb={2}>
                Blur sensitive content in images
              </Typography>
              {blurResult && <Alert severity={blurResult.type} sx={{ mb: 2, borderRadius: 2 }}>{blurResult.text}</Alert>}
              <TextField label="Image ID" fullWidth size="small" sx={{ mb: 2 }}
                value={blurId} onChange={(e) => setBlurId(e.target.value)} />
              <Box display="flex" alignItems="center" gap={1} mb={2}>
                <Typography variant="body2" color="text.secondary">Sync mode:</Typography>
                <Chip label={blurSync ? "ON" : "OFF"} size="small" clickable onClick={() => setBlurSync(!blurSync)}
                  sx={{ fontWeight: 600, background: blurSync ? "linear-gradient(195deg, #66BB6A, #43A047)" : "#e0e0e0", color: blurSync ? "#fff" : "text.secondary" }} />
              </Box>
              <Box display="flex" gap={1}>
                <Button onClick={handleBlur} disabled={blurLoading || !blurId}
                  sx={{
                    color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                    background: "linear-gradient(195deg, #FFA726, #FB8C00)",
                    "&:hover": { background: "linear-gradient(195deg, #FB8C00, #EF6C00)" },
                  }}>
                  {blurLoading ? <CircularProgress size={18} sx={{ color: "#fff" }} /> : "Send for Blur"}
                </Button>
                <Button onClick={handleGetBlur} disabled={blurLoading || !blurId}
                  sx={{
                    color: "#fff", fontWeight: 600, px: 3, borderRadius: 2,
                    background: "linear-gradient(195deg, #66BB6A, #43A047)",
                    "&:hover": { background: "linear-gradient(195deg, #43A047, #2E7D32)" },
                  }}>
                  Get Blurred Image
                </Button>
              </Box>
              {blurImageUrl && (
                <Box mt={2}>
                  <Typography variant="caption" color="text.secondary" mb={1} display="block">Blurred Result:</Typography>
                  <Box component="img" src={blurImageUrl} alt="Blurred" sx={{ maxWidth: "100%", borderRadius: 2, boxShadow: "0 2px 10px rgba(0,0,0,.15)" }} />
                </Box>
              )}
            </Box>
          </Card>
        </Grid>

        {/* Uploaded Images Table */}
        <Grid item xs={12}>
          <Card>
            <Box mx={2} mt={-4} py={4} px={2} display="flex" justifyContent="space-between" alignItems="center"
              sx={{
                background: "linear-gradient(195deg, #42424a, #191919)",
                boxShadow: "0 4px 20px 0 rgba(0,0,0,.14), 0 7px 10px -5px rgba(64,64,64,.4)",
                borderRadius: 3,
              }}>
              <Typography variant="h6" color="#fff" fontWeight="medium">
                🖼️ Uploaded Images
                <Chip label={imagesTotal} size="small" sx={{ ml: 1, color: "#fff", background: "rgba(255,255,255,.2)", fontWeight: 600, fontSize: 11 }} />
              </Typography>
              <IconButton onClick={fetchImages} sx={{ color: "#fff" }}>
                <RefreshIcon />
              </IconButton>
            </Box>
            <Box pt={3} px={0}>
              {imagesLoading ? (
                <Box textAlign="center" py={4}><CircularProgress size={24} /></Box>
              ) : (
                <Table>
                  <TableHead>
                    <TableRow>
                      {["", "Image Name", "Image ID", "Status", "Actions"].map((h) => (
                        <TableCell key={h} sx={{ fontWeight: 700, color: "text.secondary", fontSize: 11,
                          textTransform: "uppercase", letterSpacing: 0.5, borderBottom: "none", py: 1.5, px: 3 }}>
                          {h}
                        </TableCell>
                      ))}
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {images.map((img, idx) => (
                      <TableRow key={img.image_id || idx} hover sx={{ "&:last-child td": { borderBottom: "none" } }}>
                        <TableCell sx={{ py: 1.5, px: 3, width: 48 }}>
                          <Avatar sx={{ width: 36, height: 36, borderRadius: 2,
                            background: "linear-gradient(195deg, #EC407A, #D81B60)" }}>
                            <ImageIcon sx={{ fontSize: 18 }} />
                          </Avatar>
                        </TableCell>
                        <TableCell sx={{ py: 1.5, px: 3 }}>
                          <Typography variant="button" fontWeight="medium" sx={{ fontSize: 13 }}>
                            {getImageName(img)}
                          </Typography>
                        </TableCell>
                        <TableCell sx={{ py: 1.5, px: 3 }}>
                          <Typography variant="caption" color="text.secondary" sx={{ fontSize: 12, fontFamily: "monospace" }}>
                            {img.image_id || "—"}
                          </Typography>
                        </TableCell>
                        <TableCell sx={{ py: 1.5, px: 3 }}>
                          <Chip size="small"
                            label={img.ocr_result ? "Processed" : "Uploaded"}
                            sx={{
                              fontWeight: 600, fontSize: 10, height: 22, color: "#fff",
                              background: img.ocr_result
                                ? "linear-gradient(195deg, #66BB6A, #43A047)"
                                : "linear-gradient(195deg, #49a3f1, #1A73E8)",
                            }} />
                        </TableCell>
                        <TableCell sx={{ py: 1.5, px: 3 }}>
                          <Tooltip title="Copy Image ID">
                            <IconButton size="small" onClick={() => copyId(img.image_id)}>
                              <ContentCopyIcon fontSize="small" sx={{ color: "text.secondary" }} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Send to OCR">
                            <IconButton size="small" onClick={() => setOcrForm({ ...ocrForm, image_id: img.image_id, image_url: "" })}>
                              <ImageSearchIcon fontSize="small" sx={{ color: "text.secondary" }} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Send to Blur">
                            <IconButton size="small" onClick={() => setBlurId(img.image_id)}>
                              <ImageIcon fontSize="small" sx={{ color: "#FB8C00" }} />
                            </IconButton>
                          </Tooltip>
                        </TableCell>
                      </TableRow>
                    ))}
                    {images.length === 0 && (
                      <TableRow>
                        <TableCell colSpan={5} align="center" sx={{ py: 4, color: "text.secondary" }}>
                          No images uploaded yet
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              )}
            </Box>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
