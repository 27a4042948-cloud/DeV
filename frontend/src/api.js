const BASE = import.meta.env.VITE_API_URL || ""; // khi lên AWS: URL của API Gateway
const KEY = "sp_token";
export const getToken = () => localStorage.getItem(KEY);
export const setToken = (t) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY));

export async function api(path, { method = "GET", body } = {}) {
  const r = await fetch(`${BASE}/api${path}`, {
    method,
    headers: { "Content-Type": "application/json", ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await r.json(); } catch { /* không có body */ }
  if (r.status === 401 && getToken() && !path.startsWith("/auth")) { setToken(null); location.reload(); } // token hết hạn
  if (!r.ok) {
    const d = data?.detail;
    const e = new Error(typeof d === "string" ? d : d?.message || "Lỗi hệ thống");
    e.code = d?.code; e.status = r.status;
    throw e;
  }
  return data;
}
// Tải ảnh biển số: AWS -> POST thẳng lên S3 (presigned); local -> PUT vào API. Sau đó chờ OCR xong.
export async function uploadCapture(file, direction = "entry") {
  const cap = await api("/gate/captures", { method: "POST", body: { filename: file.name, content_type: file.type || "image/jpeg", direction } });
  if (cap.upload.mode === "s3") {
    const fd = new FormData();
    Object.entries(cap.upload.fields).forEach(([k, v]) => fd.append(k, v));
    fd.append("file", file); // "file" phải là trường cuối cùng
    const r = await fetch(cap.upload.url, { method: "POST", body: fd });
    if (!r.ok) throw new Error("Tải ảnh lên S3 thất bại");
  } else {
    const r = await fetch(BASE + cap.upload.url, { method: "PUT", body: file, headers: { Authorization: `Bearer ${getToken()}`, "Content-Type": file.type || "application/octet-stream" } });
    if (!r.ok) throw new Error("Tải ảnh lên thất bại");
  }
  for (let i = 0; i < 20; i++) { // chờ Lambda OCR ghi kết quả vào DynamoDB (tối đa ~20 giây)
    const c = await api(`/gate/captures/${cap.id}`);
    if (c.status !== "pending") return c;
    await new Promise((res) => setTimeout(res, 1000));
  }
  throw new Error("Nhận diện quá lâu, hãy nhập biển số bằng tay");
}
export const vnd = (n) => new Intl.NumberFormat("vi-VN").format(n) + "đ";
export const hhmm = (iso) => new Date(iso).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
export const dmy = (iso) => new Date(iso).toLocaleDateString("vi-VN");
export const dur = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${String(m % 60).padStart(2, "0")}` : `${m} phút`);
