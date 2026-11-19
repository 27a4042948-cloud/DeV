import { useCallback, useEffect, useState } from "react";
import { api, vnd, hhmm, dmy, dur } from "./api";
import ParkMap from "./ParkMap";

export default function Student() {
  const [tab, setTab] = useState("home");
  const [data, setData] = useState({});
  const [msg, setMsg] = useState(null);

  const load = useCallback(async () => {
    const [me, z, car, notes] = await Promise.all([api("/me"), api("/zones"), api("/me/car"), api("/notifications")]);
    setData({ me, z, car: car.session, notes });
  }, []);
  useEffect(() => { load().catch((e) => setMsg({ err: e.message })); }, [load]);
  const run = async (fn, ok) => {
    try { await fn(); setMsg({ ok }); await load(); } catch (e) { setMsg({ err: e.message }); }
  };

  if (!data.me) return <div className="center">Đang tải…</div>;
  const { me, z, car, notes } = data;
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
              <span className="muted small">{x.free} chỗ trống ({x.percent}% lấp đầy)</span>
            </div>
          ))}
        </div>
        <div className="card"><h3>Sơ đồ chỗ đỗ</h3><ParkMap zones={z.zones} mine={car?.slot} /></div>
      </>}
      {tab === "car" && <CarTab car={car} me={me} z={z} run={run} />}
      {tab === "wallet" && <WalletTab run={run} />}
      {tab === "hist" && <HistTab />}
      <nav>{tabs.map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => { setTab(k); setMsg(null); load(); }}>{l}</button>)}</nav>
    </main>
  );
}

function CarTab({ car, me, z, run }) {
  const [plate, setPlate] = useState("");
  const send = (lat, lng, note) => run(() => api("/me/car/location", { method: "POST", body: { lat, lng, note } }), "Đã ghi nhận vị trí xe");
  const simulate = () => send(+(car.zone_lat + (Math.random() - 0.5) * 4e-4).toFixed(6), +(car.zone_lng + (Math.random() - 0.5) * 4e-4).toFixed(6), "GPS mô phỏng");
  const gps = () => navigator.geolocation
    ? navigator.geolocation.getCurrentPosition((p) => send(p.coords.latitude, p.coords.longitude, "GPS thiết bị"), simulate, { timeout: 5000 })
    : simulate();
  return <>
    <div className="card">
      <h3>Xe đang gửi</h3>
      {!car ? <p className="muted">Xe của bạn chưa gửi trong bãi.</p> : <>
        <div className="big">{car.plate_display}</div>
        <p>{car.zone_name} · chỗ <b>{car.slot}</b></p>
        <p className="muted">Vào lúc {hhmm(car.entry_time)} · đã gửi {dur(car.minutes)} · phí dự kiến {vnd(car.est_fee)}</p>
        <ParkMap zones={z.zones.filter((x) => x.id === car.zone)} mine={car.slot} />
        <button className="btn" onClick={gps}>📍 Ghi nhận vị trí xe bằng GPS</button>
        {car.location && <p className="small">Vị trí đã lưu lúc {hhmm(car.location.ts)} ({car.location.note}) –{" "}
          <a className="link" target="_blank" rel="noreferrer" href={`https://www.google.com/maps?q=${car.location.lat},${car.location.lng}`}>Mở bản đồ</a></p>}
      </>}
    </div>
    <div className="card">
      <h3>Xe đã đăng ký</h3>
      {me.vehicles.map((v) => <div key={v.plate} className="row"><b>{v.display}</b><span className="muted">{v.model}</span></div>)}
      <div className="inline">
        <input placeholder="Thêm biển số mới" value={plate} onChange={(e) => setPlate(e.target.value)} />
        <button className="btn" onClick={() => run(() => api("/me/vehicles", { method: "POST", body: { plate } }).then(() => setPlate("")), "Đã thêm xe")}>Thêm</button>
      </div>
    </div>
  </>;
}

function WalletTab({ run }) {
  const [tx, setTx] = useState([]);
  const [amt, setAmt] = useState(50000);
  const refresh = () => api("/me/transactions").then(setTx);
  useEffect(() => { refresh(); }, []);
  return <>
    <div className="card">
      <h3>Nạp tiền (mô phỏng)</h3>
      <div className="chips">{[20000, 50000, 100000, 200000].map((v) => <button key={v} className={"chip" + (amt === v ? " on" : "")} onClick={() => setAmt(v)}>{vnd(v)}</button>)}</div>
      <button className="btn" onClick={() => run(() => api("/me/topup", { method: "POST", body: { amount: amt } }).then(refresh), `Đã nạp ${vnd(amt)}`)}>Nạp {vnd(amt)}</button>
    </div>
    <div className="card"><h3>Lịch sử giao dịch</h3>
      {tx.map((t) => <div key={t.id} className="row"><div><div>{t.note}</div><div className="muted small">{dmy(t.ts)} {hhmm(t.ts)}</div></div>
        <b className={t.amount > 0 ? "pos" : "neg"}>{t.amount > 0 ? "+" : ""}{vnd(t.amount)}</b></div>)}
    </div>
  </>;
}

function HistTab() {
  const [rows, setRows] = useState([]);
  useEffect(() => { api("/me/sessions").then(setRows); }, []);
  return <div className="card"><h3>Lịch sử gửi xe</h3>
    {rows.map((s) => <div key={s.id} className="row"><div><b>{s.plate_display}</b> · {s.slot}
      <div className="muted small">{dmy(s.entry_time)} {hhmm(s.entry_time)}{s.exit_time ? ` → ${hhmm(s.exit_time)}` : " → đang gửi"}</div></div>
      <span className={"badge " + (s.status === "active" ? "green" : "")}>{s.status === "active" ? "Đang gửi" : vnd(s.fee)}</span></div>)}
  </div>;
}
