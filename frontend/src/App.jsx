import { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";
import Student from "./Student";
import Staff from "./Staff";
import Admin from "./Admin";

const DEMO = [
  ["Sinh viên", "sv001", "123456"],
  ["Nhân viên cổng", "staff", "staff123"],
  ["Quản trị", "admin", "admin123"],
  ["SV sắp hết tiền", "sv040", "123456"],
];

function Login({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [f, setF] = useState({ username: "", password: "", full_name: "", plate: "", model: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const r = await api(mode === "login" ? "/auth/login" : "/auth/register", { method: "POST", body: f });
      setToken(r.token); onLogin(r.user);
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  }

  return (
    <div className="login">
      <div className="logo">🅿️</div>
      <h1>SmartPark Campus</h1>
      <p className="muted">Nhà xe thông minh – Học viện Ngân hàng</p>
      <form className="card" onSubmit={submit}>
        <h3>{mode === "login" ? "Đăng nhập" : "Đăng ký sinh viên"}</h3>
        {mode === "register" && <>
          <input placeholder="Họ và tên" value={f.full_name} onChange={set("full_name")} required />
          <input placeholder="Biển số xe (VD: 29-B1 123.45)" value={f.plate} onChange={set("plate")} required />
          <input placeholder="Loại xe (không bắt buộc)" value={f.model} onChange={set("model")} />
        </>}
        <input placeholder="Tên đăng nhập / mã SV" value={f.username} onChange={set("username")} autoCapitalize="none" required />
        <input type="password" placeholder="Mật khẩu" value={f.password} onChange={set("password")} required />
        {err && <div className="msg err">{err}</div>}
        <button className="btn" disabled={busy}>{busy ? "Đang xử lý…" : mode === "login" ? "Đăng nhập" : "Tạo tài khoản"}</button>
        <a className="link" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(""); }}>
          {mode === "login" ? "Chưa có tài khoản? Đăng ký" : "Đã có tài khoản? Đăng nhập"}
        </a>
      </form>
      {mode === "login" && (
        <div className="card demo">
          <b>Tài khoản demo (bấm để điền)</b>
          {DEMO.map(([label, u, p]) => (
            <button key={u} type="button" className="chip" onClick={() => setF({ ...f, username: u, password: p })}>{label}: {u}</button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [me, setMe] = useState(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!getToken()) { setReady(true); return; }
    api("/me").then((d) => setMe(d.user)).catch(() => setToken(null)).finally(() => setReady(true));
  }, []);
  if (!ready) return <div className="center">Đang tải…</div>;
  if (!me) return <Login onLogin={setMe} />;
  const View = { student: Student, staff: Staff, admin: Admin }[me.role];
  const roleName = { student: "Sinh viên", staff: "Nhân viên", admin: "Quản trị" }[me.role];
  return (
    <div className="app">
      <header>
        <div><b>🅿️ SmartPark</b><div className="muted small">{me.full_name} · {roleName}</div></div>
        <button className="btn ghost" onClick={() => { setToken(null); setMe(null); }}>Đăng xuất</button>
      </header>
      <View me={me} />
    </div>
  );
}
