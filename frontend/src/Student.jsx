// Ứng dụng sinh viên (khung điện thoại): 4 tab ở thanh dưới + các trang phụ mở từ Tài khoản / Trang chủ
import { useCallback, useEffect, useRef, useState } from "react";
import { api, hhmm, dmy } from "./api";
import { Icon, ZoneBar, zoneState, money, signed, durVN, initials, txCode, dayTime, monthKey, monthLabel } from "./Ui";

const TABS = [["home", "Trang chủ", "home"], ["slots", "Chỗ trống", "slots"], ["wallet", "Ví", "wallet"], ["car", "Tìm xe", "pin"]];

export default function Student({ onLogout }) {
  const [tab, setTab] = useState("home");
  // Các trang phụ xếp chồng: "Quay lại" trở về đúng trang đã mở nó (Tài khoản → Lịch sử → Quay lại = Tài khoản)
  const [stack, setStack] = useState([]); // phần tử: account | vehicles | history | transactions | notifications
  const sub = stack[stack.length - 1] || null;
  const [d, setD] = useState(null);
  const [loadErr, setLoadErr] = useState("");
  const [toast, setToast] = useState(null);

  const load = useCallback(async () => {
    const [me, z, car, notes] = await Promise.all([api("/me"), api("/zones"), api("/me/car"), api("/notifications")]);
    setD({ me, z, cars: car.sessions, notes }); setLoadErr("");
  }, []);
  useEffect(() => { load().catch((e) => setLoadErr(e.message)); }, [load]);
  // Số chỗ trống tự làm mới mỗi 20 giây (khớp dòng "tự làm mới" trong thiết kế)
  useEffect(() => { const t = setInterval(() => load().catch(() => {}), 20000); return () => clearInterval(t); }, [load]);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 4000); return () => clearTimeout(t); }, [toast]);

  // Chạy một thao tác, báo kết quả bằng thông báo nổi rồi tải lại dữ liệu
  const run = async (fn, ok) => {
    try { await fn(); if (ok) setToast({ ok }); await load(); } catch (e) { setToast({ err: e.message }); }
  };
  const ctx = { d, run, load, onLogout, open: (s) => { setStack((st) => [...st, s]); window.scrollTo(0, 0); }, close: () => setStack((st) => st.slice(0, -1)), go: (t) => { setStack([]); setTab(t); window.scrollTo(0, 0); } };

  if (loadErr) return <div className="phone"><div className="body"><div className="msg err">{loadErr}</div><button className="btn" onClick={() => load().catch((e) => setLoadErr(e.message))}>Thử lại</button><button className="btn out" onClick={onLogout}>Đăng xuất</button></div></div>;
  if (!d) return <div className="center">Đang tải…</div>;

  const Page = sub ? SUBS[sub] : PAGES[tab];
  return (
    <div className="phone">
      <Page {...ctx} />
      {!sub && (
        <nav className="bottom" aria-label="Điều hướng chính">
          {TABS.map(([k, label, icon]) => (
            <button key={k} className={tab === k ? "on" : ""} aria-current={tab === k ? "page" : undefined} onClick={() => ctx.go(k)}><Icon name={icon} />{label}</button>
          ))}
        </nav>
      )}
      {toast && <div className={"toast msg " + (toast.err ? "err" : "ok")} role="status" onClick={() => setToast(null)}>{toast.err || toast.ok}</div>}
    </div>
  );
}

const Back = ({ title, onBack }) => (
  <div className="back"><button className="circle" aria-label="Quay lại" onClick={onBack}><Icon name="back" /></button><h1>{title}</h1></div>
);

/* ---------- Trang chủ ---------- */
function Home({ d, go, open }) {
  const { me, z, cars, notes } = d, u = me.user, low = u.balance < z.fee;
  return (
    <div className="body">
      <div className="top">
        <div><div className="sub">Xin chào,</div><h1>{u.full_name}</h1></div>
        <div style={{ display: "flex", gap: 10 }}>
          <button className="circle" aria-label="Thông báo" onClick={() => open("notifications")}><Icon name="bell" size={22} />{notes.length > 0 && <span className="dot" />}</button>
          <button className="circle av" aria-label="Tài khoản của tôi" onClick={() => open("account")}>{initials(u.full_name)}</button>
        </div>
      </div>

      <div className="hero">
        <div><div style={{ fontSize: 14 }}>Số dư ví SmartPay</div><div className="big">{money(u.balance)}</div></div>
        <div className="row2">
          <button className="btn white" onClick={() => go("wallet")}>Nạp tiền</button>
          <button className="btn out-w" onClick={() => open("transactions")}>Lịch sử</button>
        </div>
      </div>

      {low && (
        <div className="match bad">
          <div className="tt"><Icon name="alert" size={22} />Số dư ví không đủ</div>
          <p className="small">Cần nạp thêm tối thiểu {money(z.fee - u.balance)} để xe được vào và ra bãi.</p>
          <button className="btn sm auto" onClick={() => go("wallet")}>Nạp tiền ngay</button>
        </div>
      )}

      {cars.length === 0 ? (
        <div className="card empty">
          <div className="ic"><Icon name="slots" size={28} /></div>
          <h2>Bạn chưa gửi xe</h2>
          <p className="muted" style={{ fontSize: 14 }}>Khi xe qua cổng, phiên gửi xe sẽ tự hiện ở đây.</p>
          <button className="btn out" onClick={() => open("history")}>Xem lịch sử gửi xe</button>
        </div>
      ) : cars.map((c) => (
        <div className="card" key={c.id}>
          <div className="head"><span className="muted" style={{ fontSize: 14 }}>Xe đang gửi</span><span className="pill ok">Đang trong bãi</span></div>
          <div className="plate">{c.plate_display}</div>
          <div className="kv">
            <div><div className="k">Vào bãi</div><div className="v">{hhmm(c.entry_time)}</div></div>
            <div><div className="k">Khu đỗ</div><div className="v">{c.zone_name}</div></div>
            <div><div className="k">Đã gửi</div><div className="v">{durVN(c.minutes)}</div></div>
            <div><div className="k">Phí tạm tính</div><div className="v">{money(c.est_fee)}</div></div>
          </div>
          <button className="btn light" onClick={() => go("car")}>Tìm xe của tôi</button>
        </div>
      ))}

      <div className="card">
        <div className="head"><h2>Chỗ trống lúc này</h2><button onClick={() => go("slots")}>Xem chi tiết</button></div>
        {z.zones.map((x) => <ZoneBar key={x.id} z={x} />)}
      </div>
    </div>
  );
}

/* ---------- Chỗ trống (Smart Allocation) ---------- */
function Slots({ d }) {
  const { zones, recommended } = d.z;
  const free = zones.reduce((a, x) => a + x.free, 0), cap = zones.reduce((a, x) => a + x.capacity, 0);
  const best = zones.find((x) => x.id === recommended);
  return (
    <div className="body">
      <div><h1 style={{ fontSize: 24 }}>Chỗ trống</h1><div className="sub">Tự làm mới sau mỗi 20 giây</div></div>
      <div className="card">
        <div className="muted" style={{ fontSize: 14 }}>Tổng chỗ còn trống</div>
        <div className="slotn"><b>{free}</b><span>/ {cap} chỗ</span></div>
        <div className="legend"><span><i style={{ background: "var(--ok)" }} />Còn nhiều</span><span><i style={{ background: "var(--wn-bar)" }} />Sắp đầy</span><span><i style={{ background: "var(--bad)" }} />Gần đầy / đầy</span></div>
      </div>
      {zones.map((x) => {
        const s = zoneState(x);
        return (
          <div className="card" key={x.id}>
            <div className="head"><h2>{x.name}</h2><span className={"pill " + s.cls}>{s.name}</span></div>
            <div className="slotn"><b>{x.free}</b><span>chỗ trống · đang gửi {x.used}/{x.capacity} xe</span></div>
            <div className={"zbar " + s.cls}><div className="track"><i style={{ width: Math.min(100, x.percent) + "%" }} /></div></div>
          </div>
        );
      })}
      {best && <div className="msg info">Gợi ý: {best.name} còn nhiều chỗ nhất. Giờ cao điểm là đầu ca học, nên đến sớm hoặc chọn khu còn nhiều chỗ.</div>}
    </div>
  );
}

/* ---------- Ví SmartPay ---------- */
function Wallet({ d, run, open }) {
  const [tx, setTx] = useState([]);
  const [amt, setAmt] = useState(50000);
  const [busy, setBusy] = useState(false);
  // Giữ nguyên mã yêu cầu tới khi nạp thành công: bấm lại sau lỗi mạng cũng không bị cộng đôi
  const requestId = useRef(null);
  const refresh = () => api("/me/transactions").then(setTx);
  useEffect(() => { refresh(); }, []);
  const topup = async () => {
    requestId.current ||= `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    setBusy(true);
    await run(() => api("/me/topup", { method: "POST", body: { amount: amt, request_id: requestId.current } }).then(() => { requestId.current = null; return refresh(); }), `Đã nạp ${money(amt)}`);
    setBusy(false);
  };
  return (
    <div className="body">
      <h1 style={{ fontSize: 24 }}>Ví SmartPay</h1>
      <div className="hero">
        <div><div style={{ fontSize: 14 }}>Số dư hiện tại</div><div className="big">{money(d.me.user.balance)}</div></div>
        <div style={{ fontSize: 14 }}>Ví nội bộ · tự động trừ phí khi xe ra khỏi bãi</div>
      </div>
      <div className="card">
        <h2>Nạp tiền</h2>
        <div className="chips">{[20000, 50000, 100000].map((v) => <button key={v} className={"chip" + (amt === v ? " on" : "")} onClick={() => { setAmt(v); requestId.current = null; }}>{money(v)}</button>)}</div>
        <button className="btn" disabled={busy} onClick={topup}>Nạp {money(amt)}</button>
        <p className="muted small">Chế độ thử nghiệm: số dư được cộng ngay, không phát sinh giao dịch tiền thật.</p>
      </div>
      <div className="card">
        <div className="head"><h2>Lịch sử giao dịch</h2><button onClick={() => open("transactions")}>Xem tất cả</button></div>
        <div className="list">{tx.slice(0, 3).map((t) => <TxRow key={t.id} t={t} />)}{tx.length === 0 && <p className="muted small">Chưa có giao dịch.</p>}</div>
      </div>
    </div>
  );
}
const TxRow = ({ t }) => (
  <div className="item"><div><div className="t">{t.note}</div><div className="s">{dayTime(t.ts)} · {txCode(t.id)}</div></div><span className={"amt" + (t.amount > 0 ? " in" : "")}>{signed(t.amount)}</span></div>
);

/* ---------- Tìm xe (Smart Location) ---------- */
function CarPage({ d, run, go }) {
  const { cars, z } = d;
  const [idx, setIdx] = useState(0);
  if (!cars.length) {
    return (
      <div className="body">
        <h1 style={{ fontSize: 24 }}>Tìm xe của tôi</h1>
        <div className="card empty"><div className="ic"><Icon name="pin" size={28} /></div><h2>Bạn chưa gửi xe</h2><p className="muted" style={{ fontSize: 14 }}>Sau khi xe vào bãi, bạn có thể lưu khu đỗ để tìm lại xe dễ hơn.</p><button className="btn out" onClick={() => go("home")}>Về trang chủ</button></div>
      </div>
    );
  }
  const car = cars[Math.min(idx, cars.length - 1)];
  return (
    <div className="body">
      <h1 style={{ fontSize: 24 }}>Tìm xe của tôi</h1>
      {cars.length > 1 && <div className="seg">{cars.map((c, i) => <button key={c.id} className={i === idx ? "on" : ""} onClick={() => setIdx(i)}>{c.plate_display}</button>)}</div>}
      <CarCard key={car.id} car={car} zones={z.zones} run={run} />
    </div>
  );
}
function CarCard({ car, zones, run }) {
  const [zone, setZone] = useState(car.zone);
  const [row, setRow] = useState(car.location?.row || "");
  const [locating, setLocating] = useState(false);
  const send = (body) => run(() => api("/me/car/location", { method: "POST", body: { session_id: car.id, row, ...body } }), "Đã lưu vị trí gửi xe");
  const warn = (text) => run(() => Promise.reject(new Error(text)));
  // Không lấy được GPS thì báo sinh viên chọn khu tay, không tự tạo toạ độ giả
  const gps = () => {
    if (!navigator.geolocation) return warn("Thiết bị không hỗ trợ GPS, hãy chọn khu thủ công");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (p) => { setLocating(false); send({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy }); },
      () => { setLocating(false); warn("Không lấy được GPS, hãy chọn khu thủ công"); },
      { enableHighAccuracy: true, timeout: 10000 });
  };
  const loc = car.location;
  return (
    <div className="card">
      <div><div className="plate">{car.plate_display}</div><div className="muted" style={{ fontSize: 14 }}>đỗ tại <b style={{ color: "var(--ink)" }}>{car.zone_name}</b> · vào lúc {hhmm(car.entry_time)}</div></div>
      {loc && <div className="msg ok">Đã lưu lúc {hhmm(loc.ts)} ({loc.source === "gps" ? "bằng GPS" : "chọn thủ công"}){loc.row ? ` · ${loc.row}` : ""}</div>}
      <div className="field"><span className="lbl">Chọn khu đỗ</span>
        <div className="chips">{zones.map((x) => <button key={x.id} className={"chip" + (zone === x.id ? " on" : "")} onClick={() => setZone(x.id)}>{x.name}</button>)}</div></div>
      <div className="field"><label htmlFor="note">Ghi chú vị trí (tùy chọn)</label><input id="note" type="text" maxLength={40} placeholder="Ví dụ: gần cột số 4" value={row} onChange={(e) => setRow(e.target.value)} /></div>
      <button className="btn" onClick={() => send({ zone })}>Lưu vị trí</button>
      <button className="btn out" disabled={locating} onClick={gps}>{locating ? "Đang lấy GPS…" : "Cập nhật vị trí đỗ bằng GPS"}</button>
      {loc?.lat != null && <a className="btn light" target="_blank" rel="noreferrer" href={`https://www.google.com/maps?q=${loc.lat},${loc.lng}`}>Chỉ đường đến xe</a>}
    </div>
  );
}

/* ---------- Các trang phụ ---------- */
function Account({ d, open, close, onLogout }) {
  const { me } = d, u = me.user;
  const rows = [
    ["vehicles", "Phương tiện của tôi", `${me.vehicles.length} biển số`],
    ["history", "Lịch sử gửi xe", "Giờ vào, giờ ra và phí"],
    ["transactions", "Lịch sử giao dịch", "Nạp tiền và trừ phí"],
    ["notifications", "Thông báo", d.notes.length ? `${d.notes.length} thông báo` : "Chưa có thông báo"],
  ];
  return (
    <div className="body">
      <Back title="Tài khoản" onBack={close} />
      <div className="card" style={{ flexDirection: "row", alignItems: "center", gap: 14 }}>
        <div className="avatar-lg">{initials(u.full_name)}</div>
        <div><div style={{ fontSize: 18, fontWeight: 700 }}>{u.full_name}</div><div className="muted small">{u.username.toUpperCase()}</div><div className="muted small">Thẻ từ: {u.card_id || "chưa được cấp"}</div></div>
      </div>
      <div className="card menu" style={{ padding: "4px 18px" }}>
        <div className="list">{rows.map(([k, t, s]) => (
          <button key={k} className="item" onClick={() => open(k)}><div><div className="t">{t}</div><div className="s">{s}</div></div><span className="ch"><Icon name="chev" /></span></button>
        ))}</div>
      </div>
      <button className="btn danger" onClick={onLogout}>Đăng xuất</button>
    </div>
  );
}

function Vehicles({ d, run, close }) {
  const [plate, setPlate] = useState("");
  const [model, setModel] = useState("Xe máy");
  return (
    <div className="body">
      <Back title="Phương tiện của tôi" onBack={close} />
      <div className="card">
        <div className="list">{d.me.vehicles.map((v) => (
          <div className="item" key={v.plate}><div><div className="t" style={{ fontSize: 18 }}>{v.display}</div><div className="s">{v.model || "Xe máy"}</div></div><span className="pill ok">Đã đăng ký</span></div>
        ))}</div>
      </div>
      <div className="card">
        <h2>Thêm phương tiện</h2>
        <div className="field"><label htmlFor="vp">Biển số xe</label><input id="vp" type="text" placeholder="Ví dụ: 29A1-123.45" value={plate} onChange={(e) => setPlate(e.target.value)} /></div>
        <div className="field"><span className="lbl">Loại xe</span><div className="seg">{["Xe máy", "Xe máy điện"].map((m) => <button key={m} className={model === m ? "on" : ""} onClick={() => setModel(m)}>{m}</button>)}</div></div>
        <button className="btn" onClick={() => run(() => api("/me/vehicles", { method: "POST", body: { plate, model } }).then(() => setPlate("")), "Đã thêm xe")}>Thêm phương tiện</button>
        <p className="muted small">Biển số phải khớp với xe khi vào bãi. Mỗi tài khoản tối đa 3 xe. Nếu không khớp, nhân viên cổng sẽ kiểm tra thủ công.</p>
      </div>
    </div>
  );
}

function History({ d, close }) {
  const [rows, setRows] = useState([]);
  const [month, setMonth] = useState("");
  useEffect(() => { api("/me/sessions").then((r) => { setRows(r); setMonth(r[0] ? monthKey(r[0].entry_time) : ""); }); }, []);
  const months = [...new Set(rows.map((s) => monthKey(s.entry_time)))];
  const list = rows.filter((s) => monthKey(s.entry_time) === month);
  const done = list.filter((s) => s.status === "completed");
  const freq = Object.entries(list.reduce((a, s) => ({ ...a, [s.zone]: (a[s.zone] || 0) + 1 }), {})).sort((a, b) => b[1] - a[1])[0];
  const zname = (id) => d.z.zones.find((x) => x.id === id)?.name || id;
  return (
    <div className="body">
      <Back title="Lịch sử gửi xe" onBack={close} />
      <div className="field"><label htmlFor="mo">Thời gian</label><select id="mo" value={month} onChange={(e) => setMonth(e.target.value)}>{months.map((m) => <option key={m} value={m}>{monthLabel(m)}</option>)}</select></div>
      <div className="stat3">
        <div><b>{list.length}</b><span>Lượt gửi</span></div>
        <div><b>{money(done.reduce((a, s) => a + (s.fee || 0), 0))}</b><span>Tổng phí</span></div>
        <div><b>{freq ? zname(freq[0]).replace("Khu ", "") : "–"}</b><span>Khu hay đỗ</span></div>
      </div>
      <div className="card"><div className="list">
        {list.map((s) => (
          <div className="item" key={s.id}>
            <div><div className="t">{dmy(s.entry_time).slice(0, 5)} · {hhmm(s.entry_time)}{s.exit_time ? ` – ${hhmm(s.exit_time)}` : " – đang gửi"}</div>
              <div className="s">{s.plate_display} · {zname(s.zone)}</div></div>
            {s.status === "active" ? <span className="pill ok sm">Trong bãi</span> : <span className="amt">{money(s.fee)}</span>}
          </div>
        ))}
        {list.length === 0 && <p className="muted small">Chưa có lượt gửi xe nào.</p>}
      </div></div>
    </div>
  );
}

function Transactions({ close }) {
  const [rows, setRows] = useState([]);
  const [f, setF] = useState("all");
  useEffect(() => { api("/me/transactions").then(setRows); }, []);
  const list = rows.filter((t) => f === "all" || t.type === f);
  const groups = [...new Set(list.map((t) => monthKey(t.ts)))];
  return (
    <div className="body">
      <Back title="Lịch sử giao dịch" onBack={close} />
      <div className="chips">{[["all", "Tất cả"], ["topup", "Nạp tiền"], ["fee", "Phí gửi xe"]].map(([k, l]) => <button key={k} className={"chip" + (f === k ? " on" : "")} onClick={() => setF(k)}>{l}</button>)}</div>
      {groups.map((g) => (
        <div className="card" key={g}><div className="month">{monthLabel(g)}</div><div className="list">{list.filter((t) => monthKey(t.ts) === g).map((t) => <TxRow key={t.id} t={t} />)}</div></div>
      ))}
      {list.length === 0 && <p className="muted center">Chưa có giao dịch.</p>}
    </div>
  );
}

function Notifications({ d, close }) {
  return (
    <div className="body">
      <Back title="Thông báo" onBack={close} />
      {d.notes.map((n) => (
        <div className="card" key={n.id} style={{ flexDirection: "row", gap: 12 }}>
          <div className="circle av" style={{ width: 40, height: 40 }}><Icon name="bell" size={20} /></div>
          <div style={{ minWidth: 0 }}><div className="t" style={{ fontWeight: 700 }}>{n.title}</div><div style={{ fontSize: 14 }}>{n.message}</div><div className="muted small">{dayTime(n.ts)}</div></div>
        </div>
      ))}
      {d.notes.length === 0 && <p className="muted center">Chưa có thông báo.</p>}
    </div>
  );
}

const PAGES = { home: Home, slots: Slots, wallet: Wallet, car: CarPage };
const SUBS = { account: Account, vehicles: Vehicles, history: History, transactions: Transactions, notifications: Notifications };