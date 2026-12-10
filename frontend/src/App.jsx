import { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";
import Login from "./Login";
import Student from "./Student";
import Staff from "./Staff";
import Admin from "./Admin";

const VIEWS = { student: Student, staff: Staff, admin: Admin };

export default function App() {
  const [me, setMe] = useState(null);
  const [ready, setReady] = useState(false);
  const [offline, setOffline] = useState(!navigator.onLine);

  useEffect(() => {
    if (!getToken()) { setReady(true); return; }
    api("/me").then((d) => setMe(d.user)).catch(() => setToken(null)).finally(() => setReady(true));
  }, []);
  // Màn hình "Mất kết nối" trong thiết kế: hiện thanh báo khi trình duyệt mất mạng
  useEffect(() => {
    const on = () => setOffline(false), off = () => setOffline(true);
    window.addEventListener("online", on); window.addEventListener("offline", off);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);

  const logout = () => { setToken(null); setMe(null); };
  if (!ready) return <div className="center">Đang tải…</div>;
  const View = me && VIEWS[me.role];
  return (
    <>
      {offline && <div className="msg err" style={{ position: "fixed", top: 0, left: 0, right: 0, zIndex: 20, borderRadius: 0, textAlign: "center" }}>Mất kết nối mạng. Dữ liệu có thể chưa mới nhất, hệ thống sẽ tự thử lại khi có mạng.</div>}
      {View ? <View me={me} onLogout={logout} /> : <Login onLogin={setMe} />}
    </>
  );
}