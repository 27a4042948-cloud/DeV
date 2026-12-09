import { useCallback, useEffect, useRef, useState } from "react";
import { api, vnd, hhmm, dmy, dur } from "./api";

export default function Student() {
  const [tab, setTab] = useState("home");
  const [data, setData] = useState({});
  const [msg, setMsg] = useState(null);

  const load = useCallback(async () => {
    const [me, z, car, notes] = await Promise.all([api("/me"), api("/zones"), api("/me/car"), api("/notifications")]);
    setData({ me, z, cars: car.sessions, notes });
  }, []);
  useEffect(() => { load().catch((e) => setMsg({ err: e.message })); }, [load]);
  const run = async (fn, ok) => {
    try { await fn(); setMsg({ ok }); await load(); } catch (e) { setMsg({ err: e.message }); }
  };

  if (!data.me) return <div className="center">Đang tải…</div>;
  const { me, z, cars, notes } = data;
  const tabs = [["home", "🅿️ Bãi xe"], ["car", "📍 Xe của tôi"], ["wallet", "💳 Ví"], ["hist", "🕘 Lịch sử"]];

  return (
    <main>
      {msg && <div className={"msg " + (msg.err ? "err" : "ok")} onClick={() => setMsg(null)}>{msg.err || msg.ok}</div>}
      <div className="card balance">
        <span className="muted">Số dư ví</span><b>{vnd(me.user.balance)}</b>
        {me.user.balance < 3000 && <span className="badge red">Không đủ để vào bãi – hãy nạp tiền</span>}
      </div>
      {tab === "home" && <>
        {notes.map((n) => <div key={n.id} className="card note"><b>📢 {n.title}</b><div>{n.message}</div></div>)}
        <div className="card">
          <h3>Tình trạng bãi xe</h3>
          {z.zones.map((x) => (
            <div key={x.id} className="bar-row">
              <span>{x.name} {z.recommended === x.id && <span className="badge green">Nên đỗ</span>}</span>
              <div className="bar"><div style={{ width: x.percent + "%" }} className={x.percent > 85 ? "fill red" : "fill"} /></div>
              <span className="muted small">Đang gửi {x.used}/{x.capacity} xe · còn {x.free} chỗ</span>
            </div>
          ))}
        </div>
      </>}
      {tab === "car" && <CarTab cars={cars} me={me} z={z} run={run} />}
      {tab === "wallet" && <WalletTab run={run} />}
      {tab === "hist" && <HistTab zones={z.zones} />}
      <nav>{tabs.map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => { setTab(k); setMsg(null); load(); }}>{l}</button>)}</nav>
    </main>
  );
}

function CarTab({ cars, me, z, run }) {
  const [plate, setPlate] = useState("");
  return <>
    {cars.length === 0 && <div className="card"><h3>Xe đang gửi</h3><p className="muted">Xe của bạn chưa gửi trong bãi.</p></div>}
    {cars.map((c) => <ParkedCar key={c.id} car={c} zones={z.zones} run={run} />)}
    <div className="card">
      <h3>Xe đã đăng ký</h3>
      {me.vehicles.map((v) => <div key={v.plate} className="row"><b>{v.display}</b><span className="muted">{v.model}</span></div>)}
      <p className="muted small">Thẻ từ: {me.user.card_id || "chưa được cấp – liên hệ quản lý nhà xe"}</p>
      <div className="inline">
        <input placeholder="Thêm biển số mới" value={plate} onChange={(e) => setPlate(e.target.value)} />
        <button className="btn" onClick={() => run(() => api("/me/vehicles", { method: "POST", body: { plate } }).then(() => setPlate("")), "Đã thêm xe")}>Thêm</button>
      </div>
    </div>
  </>;
}

function ParkedCar({ car, zones, run }) {
  const [zone, setZone] = useState(car.zone);
  const [row, setRow] = useState(car.location?.row || "");
  const [locating, setLocating] = useState(false);
  const send = (body) => run(() => api("/me/car/location", { method: "POST", body: { session_id: car.id, row, ...body } }).then((r) => setZone(r.zone)), "Đã cập nhật vị trí gửi xe");
  const fail = (text) => run(() => Promise.reject(new Error(text)));
  // Không lấy được GPS thì báo cho sinh viên chọn tay, không tự tạo toạ độ
  const gps = () => {
    if (!navigator.geolocation) return fail("Thiết bị không hỗ trợ GPS, hãy chọn khu thủ công");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (p) => { setLocating(false); send({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy }); },
      () => { setLocating(false); fail("Không lấy được GPS, hãy chọn khu thủ công"); },
      { enableHighAccuracy: true, timeout: 10000 });
  };
  const loc = car.location;
  return <div className="card">
    <h3>Xe đang gửi</h3>
    <div className="big">{car.plate_display}</div>
    <p><b>{car.zone_name}</b></p>
    <p className="muted">Vào lúc {hhmm(car.entry_time)} · đã gửi {dur(car.minutes)} · phí dự kiến {vnd(car.est_fee)}</p>
    <button className="btn" disabled={locating} onClick={gps}>{locating ? "Đang lấy GPS…" : "📍 Cập nhật vị trí bằng GPS"}</button>
    <p className="muted small">GPS kém chính xác? Chọn thủ công:</p>
    <select value={zone} onChange={(e) => setZone(e.target.value)}>{zones.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
    <input placeholder="Dãy / ghi chú (không bắt buộc)" maxLength={40} value={row} onChange={(e) => setRow(e.target.value)} />
    <button className="btn ghost" onClick={() => send({ zone })}>Lưu khu đã chọn</button>
    {loc && <p className="small">Đã lưu lúc {hhmm(loc.ts)} ({loc.source === "manual" ? "chọn thủ công" : "GPS"}){loc.row ? ` · ${loc.row}` : ""}
      {loc.lat != null && <>{" – "}<a className="link" target="_blank" rel="noreferrer" href={`https://www.google.com/maps?q=${loc.lat},${loc.lng}`}>Mở bản đồ</a></>}</p>}
  </div>;
}

function WalletTab({ run }) {
  const [tx, setTx] = useState([]);
  const [amt, setAmt] = useState(50000);
  const refresh = () => api("/me/transactions").then(setTx);
  const [busy, setBusy] = useState(false);
  // Giữ nguyên mã yêu cầu cho tới khi nạp thành công: bấm lại sau lỗi mạng không bị cộng đôi
  const requestId = useRef(null);
  const topup = async () => {
    requestId.current ||= `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    setBusy(true);
    await run(() => api("/me/topup", { method: "POST", body: { amount: amt, request_id: requestId.current } })
      .then(() => { requestId.current = null; return refresh(); }), `Đã nạp ${vnd(amt)}`);
    setBusy(false);
  };
  useEffect(() => { refresh(); }, []);
  return <>
    <div className="card">
      <h3>Nạp tiền (mô phỏng)</h3>
      <div className="chips">{[20000, 50000, 100000, 200000].map((v) => <button key={v} className={"chip" + (amt === v ? " on" : "")} onClick={() => { setAmt(v); requestId.current = null; }}>{vnd(v)}</button>)}</div>
      <button className="btn" disabled={busy} onClick={topup}>Nạp {vnd(amt)}</button>
    </div>
    <div className="card"><h3>Lịch sử giao dịch</h3>
      {tx.map((t) => <div key={t.id} className="row"><div><div>{t.note}</div><div className="muted small">{dmy(t.ts)} {hhmm(t.ts)}</div></div>
        <b className={t.amount > 0 ? "pos" : "neg"}>{t.amount > 0 ? "+" : ""}{vnd(t.amount)}</b></div>)}
    </div>
  </>;
}

function HistTab({ zones }) {
  const [rows, setRows] = useState([]);
  useEffect(() => { api("/me/sessions").then(setRows); }, []);
  return <div className="card"><h3>Lịch sử gửi xe</h3>
    {rows.map((s) => <div key={s.id} className="row"><div><b>{s.plate_display}</b> · {zones.find((x) => x.id === s.zone)?.name}
      <div className="muted small">{dmy(s.entry_time)} {hhmm(s.entry_time)}{s.exit_time ? ` → ${hhmm(s.exit_time)}` : " → đang gửi"}</div></div>
      <span className={"badge " + (s.status === "active" ? "green" : "")}>{s.status === "active" ? "Đang gửi" : vnd(s.fee)}</span></div>)}
  </div>;
}