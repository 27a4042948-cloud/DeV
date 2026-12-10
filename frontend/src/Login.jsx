// 3 màn hình: đăng nhập sinh viên (điện thoại), đăng ký sinh viên, đăng nhập nội bộ (nhân viên / quản trị)
import { useState } from "react";
import { api, setToken } from "./api";
import { Logo } from "./Ui";

const DEMO = [
  ["Sinh viên", "sv001", "123456"],
  ["SV sắp hết tiền", "sv040", "123456"],
  ["Nhân viên cổng", "staff", "staff123"],
  ["Quản trị", "admin", "admin123"],
];

function Demo({ fill }) {
  return (
    <details className="demo">
      <summary>Tài khoản demo</summary>
      <div className="chips">
        {DEMO.map(([label, u, p]) => <button key={u} type="button" className="chip" onClick={() => fill(u, p)}>{label}: {u}</button>)}
      </div>
    </details>
  );
}

export default function Login({ onLogin }) {
  const [mode, setMode] = useState("login"); // login | register | staff
  const [f, setF] = useState({ username: "", password: "", password2: "", full_name: "", plate: "", model: "Xe máy", agree: false });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const go = (m) => { setMode(m); setErr(""); };

  async function submit(e) {
    e.preventDefault(); setErr("");
    if (mode === "register") {
      if (f.password !== f.password2) return setErr("Hai mật khẩu chưa giống nhau");
      if (!f.agree) return setErr("Bạn cần đồng ý để hệ thống lưu thông tin phục vụ quản lý nhà xe");
    }
    setBusy(true);
    try {
      const body = mode === "register" ? { username: f.username, password: f.password, full_name: f.full_name, plate: f.plate, model: f.model } : { username: f.username, password: f.password };
      const r = await api(mode === "register" ? "/auth/register" : "/auth/login", { method: "POST", body });
      setToken(r.token); onLogin(r.user);
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  }

  if (mode === "staff") {
    return (
      <div className="split">
        <div className="side">
          <Logo />
          <h2>SmartPark Campus</h2>
          <p>Khu vực dành cho nhân viên cổng và quản trị nhà xe. Quyền truy cập được cấp theo vai trò.</p>
        </div>
        <div className="form">
          <form onSubmit={submit}>
            <h1>Đăng nhập nội bộ</h1>
            <div className="field"><label htmlFor="su">Tên đăng nhập</label><input id="su" type="text" placeholder="Nhập tên đăng nhập" value={f.username} onChange={set("username")} autoCapitalize="none" required /></div>
            <div className="field"><label htmlFor="sp">Mật khẩu</label><input id="sp" type="password" placeholder="Nhập mật khẩu" value={f.password} onChange={set("password")} required /></div>
            {err && <div className="msg err">{err}</div>}
            <button className="btn" disabled={busy}>{busy ? "Đang xử lý…" : "Đăng nhập"}</button>
            <button type="button" className="link" onClick={() => go("login")}>Đăng nhập dành cho sinh viên</button>
            <Demo fill={(u, p) => setF({ ...f, username: u, password: p })} />
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="phone">
      <form className="body login" onSubmit={submit}>
        {mode === "login" ? <>
          <div className="brand"><Logo size={26} /><div><b>SmartPark Campus</b><span className="muted small">Nhà xe thông minh · Học viện Ngân hàng</span></div></div>
          <div className="stack" style={{ gap: 8 }}><h1>Đăng nhập</h1><p className="muted">Xem chỗ trống, thanh toán và tìm lại xe ngay trên điện thoại.</p></div>
          <div className="stack" style={{ gap: 16 }}>
            <div className="field"><label htmlFor="msv">Mã sinh viên</label><input id="msv" type="text" placeholder="Nhập mã sinh viên" value={f.username} onChange={set("username")} autoCapitalize="none" required /></div>
            <div className="field"><label htmlFor="pw">Mật khẩu</label><input id="pw" type="password" placeholder="Nhập mật khẩu" value={f.password} onChange={set("password")} required /></div>
            {err && <div className="msg err">{err}</div>}
            <button className="btn lg" style={{ fontSize: 16, fontWeight: 600 }} disabled={busy}>{busy ? "Đang xử lý…" : "Đăng nhập"}</button>
          </div>
          <div className="divider"><i /><span>Lần đầu sử dụng?</span><i /></div>
          <button type="button" className="btn out" onClick={() => go("register")}>Đăng ký tài khoản sinh viên</button>
          <button type="button" className="link" onClick={() => go("staff")}>Dành cho nhân viên và quản trị</button>
          <Demo fill={(u, p) => setF({ ...f, username: u, password: p })} />
        </> : <>
          <div className="back"><button type="button" className="circle" aria-label="Quay lại" onClick={() => go("login")}>‹</button><h1 style={{ fontSize: 24 }}>Đăng ký tài khoản</h1></div>
          <div className="stack" style={{ gap: 14 }}>
            <div className="field"><label htmlFor="rn">Họ và tên</label><input id="rn" type="text" placeholder="Nhập họ và tên" value={f.full_name} onChange={set("full_name")} required /></div>
            <div className="field"><label htmlFor="ru">Mã sinh viên</label><input id="ru" type="text" placeholder="Chữ thường, số, gạch dưới (3–20 ký tự)" value={f.username} onChange={set("username")} autoCapitalize="none" required /></div>
            <div className="field"><label htmlFor="rp">Biển số xe</label><input id="rp" type="text" placeholder="Ví dụ: 29A1-123.45" value={f.plate} onChange={set("plate")} required /></div>
            <div className="field"><span className="lbl">Loại xe</span>
              <div className="seg">{["Xe máy", "Xe máy điện"].map((m) => <button type="button" key={m} className={f.model === m ? "on" : ""} onClick={() => setF({ ...f, model: m })}>{m}</button>)}</div></div>
            <div className="field"><label htmlFor="r1">Mật khẩu</label><input id="r1" type="password" placeholder="Tối thiểu 6 ký tự" value={f.password} onChange={set("password")} required /></div>
            <div className="field"><label htmlFor="r2">Nhập lại mật khẩu</label><input id="r2" type="password" placeholder="Nhập lại mật khẩu" value={f.password2} onChange={set("password2")} required /></div>
            <label className="check"><input type="checkbox" checked={f.agree} onChange={set("agree")} />Tôi đồng ý để hệ thống lưu biển số, ảnh xe vào/ra và khu đỗ phục vụ quản lý nhà xe.</label>
            {err && <div className="msg err">{err}</div>}
            <button className="btn lg" style={{ fontSize: 16, fontWeight: 600 }} disabled={busy}>{busy ? "Đang xử lý…" : "Tạo tài khoản"}</button>
          </div>
        </>}
      </form>
    </div>
  );
}