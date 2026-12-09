import { useCallback, useEffect, useRef, useState } from "react";
import { api, hhmm, vnd, uploadCapture } from "./api";

export default function Staff() {
  const [plate, setPlate] = useState("");
  const [card, setCard] = useState("");
  const [ocr, setOcr] = useState(null);
  const [res, setRes] = useState(null);
  const [recent, setRecent] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [scanning, setScanning] = useState(false);
  const file = useRef();
  const [zones, setZones] = useState([]);
  const [zone, setZone] = useState("");
  const [alerts, setAlerts] = useState([]);
  const cardFromSample = useRef(false);
  // Đổi biển số thì bỏ mã thẻ do "chọn nhanh" điền (thẻ quẹt thật vẫn giữ)
  const changePlate = (v) => { setPlate(v); if (cardFromSample.current) { setCard(""); cardFromSample.current = false; } };

  const load = useCallback(() => { api("/gate/recent").then(setRecent); api("/gate/vehicles").then(setVehicles); api("/zones").then((d) => setZones(d.zones)); api("/gate/alerts").then(setAlerts); }, []);
  useEffect(load, [load]);

  async function scan(e) {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    setScanning(true); setOcr(null); setRes(null);
    try {
      const c = await uploadCapture(f);
      if (c.status === "done") { setOcr(c); changePlate(c.display); }
      else setRes({ ok: false, text: c.status === "no_plate" ? "Không đọc được biển số trong ảnh, hãy nhập tay" : "Lỗi nhận diện: " + (c.error || "") });
    } catch (e2) { setRes({ ok: false, text: e2.message }); } finally { setScanning(false); }
  }
  async function act(kind) {
    try {
      const body = kind === "entry" ? { plate, card_id: card, zone: zone || null } : { plate, card_id: card };
      const r = await api(`/gate/${kind}`, { method: "POST", body });
      setRes({ ok: true, text: `${r.owner}: ${r.message}` }); setPlate(""); setCard(""); setOcr(null); cardFromSample.current = false; load();
    } catch (e) { setRes({ ok: false, text: e.message, code: e.code }); load(); }
  }
  const samples = vehicles.filter((v) => (v.balance >= 3000 || v.inside)).slice(0, 40);

  return (
    <main>
      <div className="card">
        <h3>Cổng ra/vào</h3>
        <input className="plate" placeholder="Biển số (VD: 29-B1 123.45)" value={plate} onChange={(e) => { changePlate(e.target.value); setOcr(null); }} />
        <input type="file" accept="image/*" capture="environment" hidden ref={file} onChange={scan} />
        <button className="btn ghost" disabled={scanning} onClick={() => file.current.click()}>{scanning ? "Đang nhận diện…" : "📷 Chụp / chọn ảnh biển số"}</button>
        {ocr && <p className={"small " + (ocr.confidence < 0.8 ? "neg" : "pos")}>OCR{ocr.provider === "simulated" ? " (mô phỏng)" : ""}: {ocr.display} · độ tin cậy {Math.round(ocr.confidence * 100)}%
          {ocr.confidence < 0.8 && " – thấp, hãy kiểm tra lại bằng mắt"}{!ocr.registered && " – chưa đăng ký"}</p>}
        <input placeholder="💳 Quẹt thẻ từ (bắt buộc)" value={card} onChange={(e) => { setCard(e.target.value); cardFromSample.current = false; }} autoCapitalize="characters" />
        <select value={zone} onChange={(e) => setZone(e.target.value)}>
          <option value="">Khu: tự phân bổ (còn nhiều chỗ nhất)</option>
          {zones.map((z) => <option key={z.id} value={z.id} disabled={!z.free}>{z.name} – {z.used}/{z.capacity} xe</option>)}
        </select>
        <div className="inline">
          <button className="btn" disabled={!plate || !card} onClick={() => act("entry")}>⬇️ Cho xe VÀO</button>
          <button className="btn dark" disabled={!plate || !card} onClick={() => act("exit")}>⬆️ Cho xe RA</button>
        </div>
        {res && <div className={"msg " + (res.ok ? "ok" : "err")}>{res.text}</div>}
      </div>
      <div className="card"><h3>Số lượng theo khu</h3>
        {zones.map((z) => <div key={z.id} className="row"><b>{z.name}</b><span className="muted">{z.used}/{z.capacity} xe · còn {z.free}</span></div>)}
      </div>
      {alerts.length > 0 && <div className="card"><h3>🚨 Cảnh báo cần xử lý</h3>
        {alerts.map((a) => <div key={a.id} className="row"><div>{a.message}<div className="muted small">{hhmm(a.ts)}</div></div><span className={"badge " + (a.level === "danger" ? "red" : "amber")}>{a.type}</span></div>)}
      </div>}
      <div className="card">
        <h3>Chọn nhanh biển số mẫu</h3>
        <div className="chips">{samples.map((v) => <button key={v.plate} className={"chip" + (v.inside ? " in" : "")} title={v.name}
          onClick={() => { setPlate(v.display); setCard(v.card_id || ""); cardFromSample.current = true; }}>{v.display} {v.inside ? "🟢" : ""}</button>)}</div>
        <p className="muted small">🟢 = đang trong bãi. Chọn xe sẽ giả lập quẹt thẻ của chủ xe; sửa mã thẻ để thử tình huống không khớp.</p>
      </div>
      <div className="card"><h3>Nhật ký gần đây</h3>
        {recent.map((s) => <div key={s.id} className="row"><div><b>{s.plate_display}</b> · {s.owner}
          <div className="muted small">{zones.find((z) => z.id === s.zone)?.name} · vào {hhmm(s.entry_time)}{s.exit_time ? ` · ra ${hhmm(s.exit_time)}` : ""}</div></div>
          <span className={"badge " + (s.status === "active" ? "green" : "")}>{s.status === "active" ? "Trong bãi" : vnd(s.fee)}</span></div>)}
      </div>
    </main>
  );
}