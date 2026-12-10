// Quản trị nhà xe: menu bên trái + các trang Tổng quan, Phiên gửi xe, Giao dịch, Cảnh báo, Sinh viên và thẻ, Khu đỗ, Thông báo
import { useCallback, useEffect, useState } from "react";
import { api, hhmm, dmy } from "./api";
import { Logo, money, signed, dayTime, txCode, zoneState, ZoneBar, ALERT_LABEL, LEVEL_CLS } from "./Ui";

const PAGES = [["overview", "Tổng quan"], ["sessions", "Phiên gửi xe"], ["txs", "Giao dịch"], ["alerts", "Cảnh báo"], ["students", "Sinh viên và thẻ từ"], ["zones", "Khu đỗ"], ["notify", "Thông báo"]];

export default function Admin({ me, onLogout }) {
  const [page, setPage] = useState("overview");
  const [s, setS] = useState(null);
  const [err, setErr] = useState("");
  const loadStats = useCallback(() => api("/admin/stats").then(setS).catch((e) => setErr(e.message)), []);
  useEffect(() => { loadStats(); }, [loadStats, page]);

  const Page = { overview: Overview, sessions: Sessions, txs: Transactions, alerts: Alerts, students: Students, zones: Zones, notify: Notify }[page];
  return (
    <div className="adm">
      <nav aria-label="Menu quản trị">
        <div className="brand"><Logo /><div><b>SmartPark</b><span className="muted small">Quản trị nhà xe</span></div></div>
        {PAGES.map(([k, l]) => (
          <button key={k} className={page === k ? "on" : ""} aria-current={page === k ? "page" : undefined} onClick={() => setPage(k)}>
            {l}{k === "alerts" && s?.open_alerts > 0 && <span className="badge">{s.open_alerts}</span>}
          </button>
        ))}
        <div className="foot"><div>{me.full_name}</div><button className="btn neutral sm" style={{ marginTop: 8 }} onClick={onLogout}>Đăng xuất</button></div>
      </nav>
      <main>
        {err && <div className="msg err" onClick={() => setErr("")}>{err}</div>}
        {!s ? <div className="center">Đang tải…</div> : <Page s={s} reload={loadStats} setErr={setErr} go={setPage} />}
      </main>
    </div>
  );
}

const Head = ({ title, sub, children }) => (
  <div className="ph"><div><h1>{title}</h1><div className="muted" style={{ marginTop: 2 }}>{sub}</div></div><div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>{children}</div></div>
);
const today = () => new Date().toLocaleDateString("vi-VN", { weekday: "long", day: "2-digit", month: "2-digit", year: "numeric" });

// Biểu đồ cột; 2 cột cao nhất được tô đậm (giờ cao điểm)
function Bars({ items, fmt = (v) => v }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  const top = [...items].sort((a, b) => b.value - a.value).slice(0, 2).filter((i) => i.value > 0).map((i) => i.label);
  return (
    <div className="bars">{items.map((i) => (
      <div key={i.label} className={"c" + (top.includes(i.label) ? " pk" : "")}>
        <span>{fmt(i.value)}</span><i style={{ height: Math.max(2, (i.value / max) * 130) }} /><em>{i.label}</em>
      </div>
    ))}</div>
  );
}

/* ---------- Tổng quan ---------- */
function Overview({ s, reload, setErr, go }) {
  const [alerts, setAlerts] = useState([]);
  useEffect(() => { api("/admin/alerts").then(setAlerts); }, [s]);
  const reset = () => { if (confirm("Tạo lại toàn bộ dữ liệu mô phỏng? Tài khoản mới đăng ký sẽ bị xóa.")) api("/admin/reset-demo", { method: "POST" }).then(reload).catch((e) => setErr(e.message)); };
  const open = alerts.filter((a) => a.status === "open").slice(0, 5);
  return <>
    <Head title="Tổng quan" sub={today()}><button className="btn neutral auto" onClick={reset}>Tạo lại dữ liệu demo</button></Head>
    <div className="stats">
      <div><div className="k">Lượt xe vào hôm nay</div><div className="v">{s.entries_today}</div></div>
      <div><div className="k">Xe đang trong bãi</div><div className="v">{s.parked} <small>/ {s.capacity}</small></div></div>
      <div><div className="k">Phí đã thu hôm nay</div><div className="v">{money(s.revenue_today)}</div></div>
      <div className="alert"><div className="k">Cảnh báo chưa xử lý</div><div className="v">{s.open_alerts}</div></div>
      <div><div className="k">Tổng số dư ví sinh viên</div><div className="v">{money(s.total_balance)}</div></div>
      <div><div className="k">Hôm nay: thu phí được / lỗi</div><div className="v">{s.paid_today} <small>/ {s.failed_today}</small></div></div>
    </div>
    <div className="two">
      <section className="panel a"><div><h2>Lượt xe vào theo giờ</h2><div className="muted small">Tổng hợp 14 ngày · giờ cao điểm: {s.peak_hour}h</div></div>
        <Bars items={s.hourly.map((v, h) => ({ label: h + "h", value: v })).slice(5, 23)} fmt={(v) => (v ? v : "")} /></section>
      <section className="panel b"><h2>Tình trạng bãi theo khu</h2>{s.zones.map((z) => <ZoneBar key={z.id} z={z} />)}</section>
    </div>
    <div className="two">
      <section className="panel a"><div className="ph"><h2>Cảnh báo chưa xử lý</h2><button className="btn out sm auto" onClick={() => go("alerts")}>Xem tất cả</button></div>
        <div className="tbl"><table><thead><tr><th>Giờ</th><th>Loại</th><th>Nội dung</th></tr></thead>
          <tbody>{open.map((a) => <tr key={a.id}><td>{hhmm(a.ts)}</td><td><span className={"pill sm " + LEVEL_CLS[a.level]}>{ALERT_LABEL[a.type] || a.type}</span></td><td>{a.message}</td></tr>)}
            {open.length === 0 && <tr><td colSpan="3" className="muted">Không có cảnh báo nào cần xử lý.</td></tr>}</tbody></table></div></section>
      <section className="panel b"><h2>Doanh thu 7 ngày</h2><Bars items={s.revenue_7d.map((d) => ({ label: d.date.slice(8) + "/" + d.date.slice(5, 7), value: d.value }))} fmt={(v) => (v ? Math.round(v / 1000) + "k" : "")} />
        <p className="muted small">{s.low_balance} sinh viên có số dư dưới mức phí · {s.students} tài khoản sinh viên</p></section>
    </div>
  </>;
}

/* ---------- Phiên gửi xe ---------- */
function Sessions() {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState(""); const [st, setSt] = useState("all"); const [zone, setZone] = useState("all");
  useEffect(() => { api("/admin/sessions").then(setRows); }, []);
  const zones = [...new Map(rows.map((r) => [r.zone, r.zone_name])).entries()];
  const key = q.toLowerCase().replace(/[-. ]/g, "");
  const list = rows.filter((r) => (st === "all" || r.status === st) && (zone === "all" || r.zone === zone)
    && (!key || (r.plate + r.owner).toLowerCase().replace(/ /g, "").includes(key)));
  return <>
    <Head title="Phiên gửi xe" sub={`${rows.length} phiên gần nhất · ${rows.filter((r) => r.status === "active").length} xe đang trong bãi`} />
    <section className="panel"><div className="filters">
      <div className="field"><label htmlFor="q">Tìm biển số hoặc chủ xe</label><input id="q" type="text" placeholder="Ví dụ: 29B1" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div className="field"><label htmlFor="st">Trạng thái</label><select id="st" value={st} onChange={(e) => setSt(e.target.value)}><option value="all">Tất cả</option><option value="active">Đang trong bãi</option><option value="completed">Đã ra</option></select></div>
      <div className="field"><label htmlFor="zn">Khu</label><select id="zn" value={zone} onChange={(e) => setZone(e.target.value)}><option value="all">Tất cả</option>{zones.map(([id, n]) => <option key={id} value={id}>{n}</option>)}</select></div>
    </div></section>
    <section className="panel"><h2>Danh sách phiên</h2><div className="tbl"><table>
      <thead><tr><th>Biển số</th><th>Chủ xe</th><th>Vào</th><th>Ra</th><th>Khu</th><th>Phí</th><th>Trạng thái</th></tr></thead>
      <tbody>{list.map((r) => <tr key={r.id}><td className="b">{r.plate_display}</td><td>{r.owner}</td><td>{dayTime(r.entry_time)}</td><td>{r.exit_time ? hhmm(r.exit_time) : "—"}</td><td>{r.zone_name}</td><td>{r.fee ? money(r.fee) : "—"}</td>
        <td>{r.status === "active" ? <span className="pill ok sm">Trong bãi</span> : <span className="pill pri sm">Đã ra</span>}</td></tr>)}
        {list.length === 0 && <tr><td colSpan="7" className="muted">Không có phiên nào phù hợp.</td></tr>}</tbody></table></div></section>
  </>;
}

/* ---------- Giao dịch ---------- */
function Transactions({ s }) {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState(""); const [type, setType] = useState("all");
  useEffect(() => { api("/admin/transactions").then(setRows); }, []);
  const key = q.toLowerCase();
  const list = rows.filter((t) => (type === "all" || t.type === type) && (!key || (t.owner + t.username + t.note + t.id).toLowerCase().includes(key)));
  return <>
    <Head title="Giao dịch" sub="Ví nội bộ SmartPay · 200 giao dịch gần nhất" />
    <div className="stats">
      <div><div className="k">Phí đã thu hôm nay</div><div className="v">{money(s.revenue_today)}</div></div>
      <div><div className="k">Giao dịch trừ phí hôm nay</div><div className="v">{s.paid_today}</div></div>
      <div><div className="k">Lần thu phí lỗi hôm nay</div><div className="v">{s.failed_today}</div></div>
    </div>
    <section className="panel"><div className="filters">
      <div className="field"><label htmlFor="tq">Tìm tên, mã sinh viên hoặc biển số</label><input id="tq" type="text" placeholder="Ví dụ: sv001" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div className="field"><label htmlFor="tt">Loại</label><select id="tt" value={type} onChange={(e) => setType(e.target.value)}><option value="all">Tất cả</option><option value="fee">Phí gửi xe</option><option value="topup">Nạp tiền</option></select></div>
    </div></section>
    <section className="panel"><h2>Danh sách giao dịch</h2><div className="tbl"><table>
      <thead><tr><th>Mã</th><th>Thời gian</th><th>Tài khoản</th><th>Nội dung</th><th className="r">Số tiền</th><th className="r">Số dư sau</th></tr></thead>
      <tbody>{list.map((t) => <tr key={t.id}><td className="b">{txCode(t.id)}</td><td>{dayTime(t.ts)}</td><td>{t.owner}</td><td>{t.note}</td><td className="r b" style={{ color: t.amount > 0 ? "var(--ok)" : undefined }}>{signed(t.amount)}</td><td className="r">{money(t.balance_after)}</td></tr>)}
        {list.length === 0 && <tr><td colSpan="6" className="muted">Không có giao dịch nào phù hợp.</td></tr>}</tbody></table></div></section>
  </>;
}

/* ---------- Cảnh báo ---------- */
function Alerts({ reload }) {
  const [rows, setRows] = useState([]);
  const [f, setF] = useState("open");
  const load = useCallback(() => api("/admin/alerts").then(setRows), []);
  useEffect(() => { load(); }, [load]);
  const list = rows.filter((a) => f === "all" || a.status === f);
  const resolve = (id) => api(`/admin/alerts/${id}/resolve`, { method: "POST" }).then(() => { load(); reload(); });
  return <>
    <Head title="Cảnh báo bất thường" sub={`${rows.filter((a) => a.status === "open").length} cảnh báo chưa xử lý`}>
      <select aria-label="Hiển thị" style={{ width: 180 }} value={f} onChange={(e) => setF(e.target.value)}><option value="open">Chưa xử lý</option><option value="resolved">Đã xử lý</option><option value="all">Tất cả</option></select>
    </Head>
    <section className="panel"><div className="tbl"><table>
      <thead><tr><th>Thời gian</th><th>Loại</th><th>Nội dung</th><th>Tài khoản</th><th></th></tr></thead>
      <tbody>{list.map((a) => <tr key={a.id}><td>{dayTime(a.ts)}</td><td><span className={"pill sm " + LEVEL_CLS[a.level]}>{ALERT_LABEL[a.type] || a.type}</span></td><td>{a.message}</td><td>{a.username || "—"}</td>
        <td className="r">{a.status === "open" ? <button className="btn sm auto" onClick={() => resolve(a.id)}>Đánh dấu đã xử lý</button> : <span className="muted small">Đã xử lý</span>}</td></tr>)}
        {list.length === 0 && <tr><td colSpan="5" className="muted">Không có cảnh báo nào.</td></tr>}</tbody></table></div></section>
  </>;
}

/* ---------- Sinh viên và thẻ từ ---------- */
function Students({ s, setErr }) {
  const [users, setUsers] = useState([]);
  const [q, setQ] = useState("");
  const [cards, setCards] = useState({});
  const load = useCallback(() => api("/admin/users").then(setUsers), []);
  useEffect(() => { load(); }, [load]);
  const key = q.toLowerCase();
  const list = users.filter((u) => !key || (u.full_name + u.username + u.plates.join("")).toLowerCase().includes(key));
  const save = (u) => api(`/admin/users/${u}/card`, { method: "POST", body: { card_id: cards[u] ?? "" } })
    .then(() => { setCards(({ [u]: _, ...rest }) => rest); load(); }).catch((e) => setErr(e.message));
  return <>
    <Head title="Sinh viên và thẻ từ" sub={`${users.length} tài khoản sinh viên · quy mô thử nghiệm 30–50 tài khoản`} />
    <section className="panel"><div className="filters"><div className="field"><label htmlFor="sq">Tìm tên, mã sinh viên hoặc biển số</label><input id="sq" type="text" placeholder="SV001" value={q} onChange={(e) => setQ(e.target.value)} /></div></div></section>
    <section className="panel"><h2>Danh sách sinh viên</h2><div className="tbl"><table>
      <thead><tr><th>Mã SV</th><th>Họ tên</th><th>Biển số</th><th>Thẻ từ</th><th className="r">Số dư ví</th><th>Trạng thái</th></tr></thead>
      <tbody>{list.map((u) => (
        <tr key={u.username}><td className="b">{u.username.toUpperCase()}</td><td>{u.full_name}</td><td>{u.plates.join(", ")}</td>
          <td><div className="inline"><input type="text" aria-label={`Thẻ từ của ${u.username}`} placeholder="Chưa có thẻ" value={cards[u.username] ?? u.card_id ?? ""} onChange={(e) => setCards({ ...cards, [u.username]: e.target.value })} />
            {cards[u.username] !== undefined && <button className="btn sm auto" onClick={() => save(u.username)}>Lưu</button>}</div></td>
          <td className="r b" style={{ color: u.balance < s.fee ? "var(--bad)" : undefined }}>{money(u.balance)}</td>
          <td>{u.inside ? <span className="pill ok sm">Trong bãi</span> : <span className="muted">—</span>}</td></tr>
      ))}</tbody></table></div>
      <p className="muted small">Để trống ô thẻ rồi bấm Lưu để thu hồi thẻ. Mỗi thẻ chỉ thuộc một sinh viên.</p></section>
  </>;
}

/* ---------- Khu đỗ ---------- */
function Zones({ s }) {
  return <>
    <Head title="Khu đỗ và số lượng" sub={`Tổng ${s.capacity} chỗ · đang đỗ ${s.parked} · còn ${s.capacity - s.parked}`} />
    <div className="zcards">{s.zones.map((z) => {
      const st = zoneState(z);
      return <section className="panel" key={z.id}>
        <div className="ph"><h2>{z.name}</h2><span className={"pill sm " + st.cls}>{st.name}</span></div>
        <div className={"zbar " + st.cls}><div className="track"><i style={{ width: Math.min(100, z.percent) + "%" }} /></div></div>
        <div className="kv"><div><div className="k">Đang gửi</div><div className="v">{z.used} xe</div></div><div><div className="k">Sức chứa</div><div className="v">{z.capacity} chỗ</div></div>
          <div><div className="k">Còn trống</div><div className="v">{z.free} chỗ</div></div><div><div className="k">Lấp đầy</div><div className="v">{z.percent}%</div></div></div>
      </section>;
    })}</div>
    <p className="muted small">Sức chứa và tên khu được đặt trong file config.py của backend. Báo "Sắp đầy" từ 75% và "Gần đầy" từ 90%.</p>
  </>;
}

/* ---------- Thông báo ---------- */
function Notify() {
  const [n, setN] = useState({ title: "", message: "" });
  const [msg, setMsg] = useState(null);
  const send = () => api("/admin/announce", { method: "POST", body: n }).then(() => { setMsg({ ok: "Đã gửi thông báo đến sinh viên" }); setN({ title: "", message: "" }); }).catch((e) => setMsg({ err: e.message }));
  return <>
    <Head title="Thông báo" sub="Gửi thông báo đến toàn bộ sinh viên (hiện trong ứng dụng, và qua SNS nếu đã cấu hình)" />
    <section className="panel" style={{ maxWidth: 640 }}>
      <div className="field"><label htmlFor="nt">Tiêu đề</label><input id="nt" type="text" placeholder="Ví dụ: Khu D2 đã đầy" value={n.title} onChange={(e) => setN({ ...n, title: e.target.value })} /></div>
      <div className="field"><label htmlFor="nm">Nội dung</label><textarea id="nm" rows={4} placeholder="Nội dung thông báo" value={n.message} onChange={(e) => setN({ ...n, message: e.target.value })} /></div>
      {msg && <div className={"msg " + (msg.err ? "err" : "ok")}>{msg.err || msg.ok}</div>}
      <button className="btn auto" disabled={!n.title || !n.message} onClick={send}>Gửi thông báo</button>
    </section>
  </>;
}