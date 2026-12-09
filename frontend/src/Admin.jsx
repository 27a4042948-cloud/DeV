import { useCallback, useEffect, useState } from "react";
import { api, vnd, hhmm, dmy } from "./api";

const Bars = ({ items, fmt = (v) => v }) => {
  const max = Math.max(1, ...items.map((i) => i.value));
  return <div className="chart">{items.map((i) => (
    <div key={i.label} className="col"><span className="small">{fmt(i.value)}</span>
      <div className="colbar" style={{ height: Math.max(2, (i.value / max) * 90) + "px" }} /><span className="small muted">{i.label}</span></div>))}</div>;
};

export default function Admin() {
  const [tab, setTab] = useState("dash");
  const [s, setS] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [users, setUsers] = useState([]);
  const [n, setN] = useState({ title: "", message: "" });
  const [msg, setMsg] = useState("");

  const [cards, setCards] = useState({});
  const [err, setErr] = useState("");
  const act = (promise) => { setErr(""); return promise.then(load).catch((e) => setErr(e.message)); };
  const saveCard = (u) => act(api(`/admin/users/${u}/card`, { method: "POST", body: { card_id: cards[u] ?? "" } }).then(() => setCards(({ [u]: _, ...rest }) => rest)));

  const load = useCallback(() => {
    api("/admin/stats").then(setS); api("/admin/alerts").then(setAlerts); api("/admin/users").then(setUsers);
  }, []);
  useEffect(load, [load]);
  if (!s) return <div className="center">Đang tải…</div>;
  const tabs = [["dash", "📊 Tổng quan"], ["alerts", `🚨 Cảnh báo (${s.open_alerts})`], ["users", "👥 Sinh viên"], ["notify", "📢 Thông báo"]];
  const lv = { danger: "red", warning: "amber", info: "" };

  return (
    <main>
      {err && <div className="msg err" onClick={() => setErr("")}>{err}</div>}
      {tab === "dash" && <>
        <div className="grid">
          <div className="card stat"><span className="muted">Đang gửi</span><b>{s.parked}/{s.capacity}</b></div>
          <div className="card stat"><span className="muted">Lượt vào hôm nay</span><b>{s.entries_today}</b></div>
          <div className="card stat"><span className="muted">Doanh thu hôm nay</span><b>{vnd(s.revenue_today)}</b></div>
          <div className="card stat"><span className="muted">Giờ cao điểm</span><b>{s.peak_hour}h</b></div>
          <div className="card stat"><span className="muted">Tổng số dư ví</span><b>{vnd(s.total_balance)}</b></div>
          <div className="card stat"><span className="muted">Thu phí hôm nay: được / lỗi</span><b>{s.paid_today} / {s.failed_today}</b></div>
        </div>
        <div className="card"><h3>Mức lấp đầy theo khu</h3>{s.zones.map((z) => (
          <div key={z.id} className="bar-row"><span>{z.name}</span><div className="bar"><div className={z.percent > 85 ? "fill red" : "fill"} style={{ width: z.percent + "%" }} /></div>
            <span className="muted small">{z.used}/{z.capacity} ({z.percent}%)</span></div>))}</div>
        <div className="card"><h3>Doanh thu 7 ngày</h3><Bars items={s.revenue_7d.map((d) => ({ label: d.date.slice(8) + "/" + d.date.slice(5, 7), value: d.value }))} fmt={(v) => Math.round(v / 1000) + "k"} /></div>
        <div className="card"><h3>Lượt vào theo giờ (14 ngày)</h3><Bars items={s.hourly.map((v, h) => ({ label: h % 3 === 0 ? h + "h" : "", value: v })).slice(5, 23)} fmt={() => ""} /></div>
        <p className="muted small">{s.low_balance} sinh viên có số dư dưới mức tối thiểu · {s.students} tài khoản sinh viên</p>
        <button className="btn ghost" onClick={() => { if (confirm("Tạo lại toàn bộ dữ liệu mô phỏng?")) act(api("/admin/reset-demo", { method: "POST" })); }}>🔄 Reset dữ liệu demo</button>
      </>}
      {tab === "alerts" && <div className="card"><h3>Giao dịch / sự kiện bất thường</h3>
        {alerts.map((a) => <div key={a.id} className="row"><div><span className={"badge " + lv[a.level]}>{a.type}</span> {a.message}
          <div className="muted small">{dmy(a.ts)} {hhmm(a.ts)}</div></div>
          {a.status === "open" ? <button className="btn small" onClick={() => api(`/admin/alerts/${a.id}/resolve`, { method: "POST" }).then(load)}>Xử lý</button> : <span className="muted small">Đã xử lý</span>}</div>)}</div>}
      {tab === "users" && <div className="card"><h3>Sinh viên ({users.length})</h3>
        {users.map((u) => <div key={u.username} className="row"><div><b>{u.full_name}</b> <span className="muted">({u.username})</span>
          <div className="muted small">{u.plates.join(", ")}{u.inside ? " · 🟢 trong bãi" : ""}</div>
          <div className="inline"><input placeholder="Chưa có thẻ" value={cards[u.username] ?? u.card_id ?? ""} onChange={(e) => setCards({ ...cards, [u.username]: e.target.value })} />
            {cards[u.username] !== undefined && <button className="btn small" onClick={() => saveCard(u.username)}>Lưu thẻ</button>}</div></div>
          <b className={u.balance < 3000 ? "neg" : ""}>{vnd(u.balance)}</b></div>)}</div>}
      {tab === "notify" && <div className="card"><h3>Gửi thông báo đến sinh viên</h3>
        <input placeholder="Tiêu đề" value={n.title} onChange={(e) => setN({ ...n, title: e.target.value })} />
        <textarea placeholder="Nội dung" rows={3} value={n.message} onChange={(e) => setN({ ...n, message: e.target.value })} />
        <button className="btn" onClick={() => api("/admin/announce", { method: "POST", body: n }).then(() => { setMsg("Đã gửi thông báo"); setN({ title: "", message: "" }); }).catch((e) => setErr(e.message))}>Gửi</button>
        {msg && <div className="msg ok">{msg}</div>}</div>}
      <nav>{tabs.map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => { setTab(k); load(); }}>{l}</button>)}</nav>
    </main>
  );
}