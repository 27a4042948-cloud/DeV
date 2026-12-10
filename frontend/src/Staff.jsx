// Cổng nhân viên: Xe vào / Xe ra. Bên trái là ảnh biển số, bên phải là đối chiếu biển số + thẻ từ với tài khoản.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, hhmm, uploadCapture } from "./api";
import { Icon, Logo, money, durVN, dayTime, ALERT_LABEL, LEVEL_CLS } from "./Ui";

export default function Staff({ me, onLogout }) {
  const [mode, setMode] = useState("entry"); // entry | exit
  const [plate, setPlate] = useState("");
  const [card, setCard] = useState("");
  const [zone, setZone] = useState("");
  const [look, setLook] = useState(null);    // kết quả đối chiếu từ /gate/lookup
  const [res, setRes] = useState(null);      // kết quả sau khi bấm xác nhận
  const [shot, setShot] = useState(null);    // ảnh đang nhận diện: {url, state, plate, conf}
  const [recent, setRecent] = useState([]);
  const [zones, setZones] = useState([]);
  const [fee, setFee] = useState(3000);       // mức phí lấy từ máy chủ
  const [alerts, setAlerts] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [tick, setTick] = useState(0);       // tăng lên để buộc đối chiếu lại sau mỗi thao tác
  const camera = useRef(), upload = useRef();

  const load = useCallback(() => {
    api("/gate/recent").then(setRecent); api("/zones").then((d) => { setZones(d.zones); setFee(d.fee); });
    api("/gate/alerts").then(setAlerts); api("/gate/vehicles").then(setVehicles);
  }, []);
  useEffect(load, [load]);

  // Gõ biển số hoặc quẹt thẻ xong 0,3 giây thì tự đối chiếu với tài khoản
  useEffect(() => {
    if (plate.replace(/[^0-9A-Za-zĐđ]/g, "").length < 7) { setLook(null); return; }
    let stale = false;
    const t = setTimeout(() => api(`/gate/lookup?plate=${encodeURIComponent(plate)}&card_id=${encodeURIComponent(card)}`).then((r) => !stale && setLook(r)).catch(() => !stale && setLook(null)), 300);
    return () => { stale = true; clearTimeout(t); };
  }, [plate, card, tick]);

  async function scan(e) {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    setRes(null); setShot({ url: URL.createObjectURL(f), state: "reading" });
    try {
      const c = await uploadCapture(f, mode);
      if (c.status === "done") { setShot((s) => ({ ...s, state: c.confidence < 0.8 ? "low" : "done", plate: c.display, conf: c.confidence })); setPlate(c.display); }
      else setShot((s) => ({ ...s, state: "none" }));
    } catch (err) { setShot((s) => ({ ...s, state: "error" })); setRes({ ok: false, text: err.message }); }
  }
  const SHOT_PILL = { reading: ["pri", "Đang nhận diện…"], done: ["ok", "Đã đọc biển số"], low: ["wn", "Độ tin cậy thấp, hãy kiểm tra bằng mắt"], none: ["bad", "Không đọc được biển số, hãy nhập tay"], error: ["bad", "Lỗi nhận diện"] };

  async function confirm() {
    try {
      const body = { plate, card_id: card, ...(mode === "entry" ? { zone: zone || null } : {}) };
      const r = await api(`/gate/${mode}`, { method: "POST", body });
      setRes({ ok: true, text: `${r.owner}: ${r.message}` });
      setPlate(""); setCard(""); setShot(null);
    } catch (err) { setRes({ ok: false, text: err.message }); }
    setTick((n) => n + 1); load();
  }

  const m = verdict(look, card, mode);
  const switchMode = (k) => { setMode(k); setRes(null); setShot(null); };

  return (
    <div className="wide">
      <header className="topbar">
        <div className="brand"><Logo /><div><b>SmartPark Campus</b><span className="muted small">Cổng nhân viên · Cổng chính</span></div></div>
        <div className="tabs" role="tablist">
          {[["entry", "Xe vào"], ["exit", "Xe ra"]].map(([k, l]) => <button key={k} role="tab" aria-selected={mode === k} className={mode === k ? "on" : ""} onClick={() => switchMode(k)}>{l}</button>)}
        </div>
        <div className="who"><span className="muted">Nhân viên trực: <strong style={{ color: "var(--ink)" }}>{me.full_name}</strong></span><button className="btn neutral sm auto" onClick={onLogout}>Đăng xuất</button></div>
      </header>

      <main className="gate">
        <div className="cols">
          <section className="card pad20 main">
            <div className="head"><h1>{mode === "entry" ? "Ảnh xe vào" : "Ảnh xe ra"}</h1>{shot && <span className={"pill " + SHOT_PILL[shot.state][0]}>{SHOT_PILL[shot.state][1]}</span>}</div>
            <div className="shot">
              {shot ? <img src={shot.url} alt="Ảnh biển số vừa chụp" /> : <div className="hint">Vùng hiển thị ảnh từ camera cổng hoặc ảnh tải lên</div>}
              {shot?.plate && <div className={"tag" + (shot.state === "low" ? " low" : "")}>{shot.plate}</div>}
            </div>
            <input type="file" accept="image/*" capture="environment" hidden ref={camera} onChange={scan} />
            <input type="file" accept="image/*" hidden ref={upload} onChange={scan} />
            <div className="row2" style={{ justifyContent: "flex-start" }}>
              <button className="btn neutral sm auto" style={{ flex: "none" }} onClick={() => camera.current.click()}>Chụp lại</button>
              <button className="btn neutral sm auto" style={{ flex: "none" }} onClick={() => upload.current.click()}>Tải ảnh lên</button>
            </div>
          </section>

          <section className="card pad20 side">
            <h2 className="h18">Đối chiếu với tài khoản</h2>
            <div className="field"><label htmlFor="gp">Biển số nhận diện</label><input id="gp" className="plate-in" type="text" placeholder="29A1-123.45" value={plate} onChange={(e) => { setPlate(e.target.value); setRes(null); }} /></div>
            <div className="field"><label htmlFor="gc">Quẹt thẻ từ (bắt buộc)</label><input id="gc" type="text" placeholder="Mã thẻ" autoCapitalize="characters" value={card} onChange={(e) => { setCard(e.target.value); setRes(null); }} /></div>
            {mode === "entry" && (
              <div className="field"><label htmlFor="gz">Khu gửi</label>
                <select id="gz" value={zone} onChange={(e) => setZone(e.target.value)}>
                  <option value="">Tự phân bổ (khu còn nhiều chỗ nhất)</option>
                  {zones.map((z) => <option key={z.id} value={z.id} disabled={!z.free}>{z.name} · {z.used}/{z.capacity} xe</option>)}
                </select></div>
            )}
            <div className={"match " + m.cls}>
              <div className="tt">{m.cls === "ok" ? <Icon name="check" size={22} sw={2.4} /> : m.cls ? <Icon name="alert" size={22} /> : null}{m.title}</div>
              {look?.owner && (
                <dl>
                  <dt>Chủ xe</dt><dd>{look.owner.name} · sinh viên</dd>
                  <dt>Loại xe</dt><dd>{look.owner.model || "Xe máy"}</dd>
                  {look.session && <><dt>Vào bãi</dt><dd>{hhmm(look.session.entry_time)} · {look.session.zone_name}</dd><dt>Thời gian gửi</dt><dd>{durVN(look.session.minutes)}</dd></>}
                  <dt>Số dư ví</dt><dd>{money(look.owner.balance)}{mode === "exit" && look.session ? ` → ${money(look.owner.balance - look.fee)}` : ` · ${look.owner.balance >= look.fee ? "đủ trả phí" : "không đủ phí"}`}</dd>
                </dl>
              )}
            </div>
            {res && <div className={"msg " + (res.ok ? "ok" : "err")} role="status">{res.text}</div>}
            <button className="btn lg" disabled={!plate || !card} onClick={confirm}>{mode === "entry" ? "Xác nhận cho xe vào" : "Xác nhận cho xe ra"}</button>
            {!card && plate && <p className="muted small">Cần quẹt thẻ từ để đối chiếu với biển số trước khi xác nhận.</p>}
          </section>
        </div>

        <div className="cols">
          <section className="card pad20 main">
            <h2 className="h18">Xe vừa xử lý</h2>
            <div className="tbl"><table>
              <thead><tr><th>Giờ</th><th>Biển số</th><th>Chủ xe</th><th>Khu</th><th>Kết quả</th></tr></thead>
              <tbody>{recent.map((s) => (
                <tr key={s.id}><td>{hhmm(s.exit_time || s.entry_time)}</td><td className="b">{s.plate_display}</td><td>{s.owner}</td>
                  <td>{zones.find((z) => z.id === s.zone)?.name || s.zone}</td>
                  <td>{s.status === "active" ? <span className="pill ok sm">Trong bãi</span> : <span className="pill pri sm">Đã trừ {money(s.fee)}</span>}</td></tr>
              ))}</tbody>
            </table></div>
          </section>
          <section className="card pad20 side">
            <h2 className="h18">Số lượng theo khu</h2>
            <div className="list">{zones.map((z) => <div className="item" key={z.id}><b>{z.name}</b><span className="muted">{z.used}/{z.capacity} xe · còn {z.free}</span></div>)}</div>
            {alerts.length > 0 && <>
              <h2 className="h18" style={{ marginTop: 6 }}>Cảnh báo cần xử lý</h2>
              <div className="list">{alerts.slice(0, 5).map((a) => (
                <div className="item" key={a.id}><div><span className={"pill sm " + LEVEL_CLS[a.level]}>{ALERT_LABEL[a.type] || a.type}</span><div className="s" style={{ marginTop: 4 }}>{a.message}</div></div><span className="muted small">{hhmm(a.ts)}</span></div>
              ))}</div>
            </>}
          </section>
        </div>

        <details className="card pad20">
          <summary style={{ fontWeight: 600, cursor: "pointer" }}>Dữ liệu mẫu để thử (giả lập quẹt thẻ)</summary>
          <div className="chips" style={{ marginTop: 12 }}>
            {vehicles.filter((v) => (mode === "entry" ? !v.inside && v.balance >= fee : v.inside)).slice(0, 30).map((v) => (
              <button key={v.plate} className={"chip" + (v.inside ? " inside" : "")} title={v.name} onClick={() => { setPlate(v.display); setCard(v.card_id || ""); setRes(null); }}>{v.display}</button>
            ))}
          </div>
          <p className="muted small" style={{ marginTop: 8 }}>Chọn xe sẽ điền biển số và mã thẻ của chủ xe. Sửa mã thẻ để thử tình huống "thẻ và biển số không khớp".</p>
        </details>
      </main>
    </div>
  );
}

// Kết luận hiển thị ở khung đối chiếu (chỉ xem trước; quyết định cuối do máy chủ)
function verdict(look, card, mode) {
  if (!look) return { cls: "", title: "Nhập biển số và quẹt thẻ để đối chiếu" };
  if (!look.registered && !look.session) return { cls: "wn", title: "Biển số chưa đăng ký" };
  if (look.card === "unknown") return { cls: "bad", title: "Thẻ chưa được cấp hoặc đã thu hồi" };
  if (look.card === "mismatch") return { cls: "bad", title: "Thẻ và biển số không khớp, giữ xe chờ quản lý xác minh" };
  if (!card || look.card === "none") return { cls: "", title: "Đã tìm thấy tài khoản, chờ quẹt thẻ từ" };
  if (mode === "entry" && look.session) return { cls: "wn", title: "Xe này đã có phiên gửi đang mở" };
  if (mode === "exit" && !look.session) return { cls: "wn", title: "Không có phiên gửi đang mở cho biển này" };
  if (look.owner.balance < look.fee) return { cls: "bad", title: `Số dư không đủ (cần tối thiểu ${money(look.fee)})` };
  return { cls: "ok", title: "Khớp biển số và thẻ đã đăng ký" };
}