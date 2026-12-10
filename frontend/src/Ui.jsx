// Thành phần và hàm dùng chung cho cả 3 giao diện
import { dmy, hhmm } from "./api";

export const money = (n) => new Intl.NumberFormat("vi-VN").format(n ?? 0) + " đ";
export const signed = (n) => (n > 0 ? "+" : "−") + money(Math.abs(n));
export const durVN = (m) => (m >= 60 ? `${Math.floor(m / 60)} giờ ${m % 60} phút` : `${m} phút`);
export const initials = (name = "") => name.trim().split(/\s+/).slice(-2).map((w) => w[0]).join("").toUpperCase() || "?";
export const txCode = (id = "") => "#" + id.split("-").pop().slice(-6).toUpperCase();
export const dayTime = (iso) => `${dmy(iso).slice(0, 5)} · ${hhmm(iso)}`;
export const monthKey = (iso) => iso.slice(0, 7);
export const monthLabel = (k) => `Tháng ${k.slice(5, 7)}/${k.slice(0, 4)}`;

// Nhãn tiếng Việt cho từng loại cảnh báo của backend
export const ALERT_LABEL = {
  UNREGISTERED_PLATE: "Biển số chưa đăng ký",
  INSUFFICIENT_BALANCE: "Số dư không đủ",
  PLATE_MISMATCH: "Thẻ và biển số không khớp",
  UNKNOWN_CARD: "Thẻ không hợp lệ",
  DUPLICATE_TXN: "Giao dịch trừ phí lặp",
  NO_ACTIVE_SESSION: "Xe ra không có phiên gửi",
};
export const LEVEL_CLS = { danger: "bad", warning: "wn", info: "pri" };

// Trạng thái của một khu theo tỉ lệ lấp đầy (ngưỡng 75% / 90% như màn hình "Khu đỗ" trong thiết kế)
export const zoneState = (z) => {
  if (z.free === 0) return { cls: "bad", text: "Đã đầy", name: "Đã đầy" };
  if (z.percent >= 90) return { cls: "bad", text: `Gần đầy · còn ${z.free} chỗ`, name: "Gần đầy" };
  if (z.percent >= 75) return { cls: "wn", text: `Sắp đầy · còn ${z.free} chỗ`, name: "Sắp đầy" };
  return { cls: "ok", text: `Còn ${z.free} chỗ`, name: "Còn nhiều" };
};

const PATHS = {
  logo: "M9 20V5h4.5a3.8 3.8 0 0 1 0 7.6H9",
  home: "M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4v-5H9v5H5a1 1 0 0 1-1-1z",
  slots: "M10 16V8h3a2.2 2.2 0 0 1 0 4.4h-3",
  wallet: "M4 7.5A2.5 2.5 0 0 1 6.5 5H18v3",
  pin: "M12 21s6-5.4 6-10.2A6 6 0 0 0 6 10.8C6 15.6 12 21 12 21z",
  bell: "M6 16v-5a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4",
  back: "M15 5l-7 7 7 7",
  chev: "M9 6l6 6-6 6",
  check: "M5 12.5l4.5 4.5L19 7.5",
  alert: "M12 4l9 16H3zM12 10v4M12 17.5v.01",
};
export function Icon({ name, size = 24, sw = 1.8 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: "none" }}>
      {name === "slots" && <rect x="4" y="4" width="16" height="16" rx="3" />}
      {name === "wallet" && <><rect x="4" y="8" width="16" height="11" rx="2" /><circle cx="16" cy="13.5" r="1" fill="currentColor" /></>}
      {name === "pin" && <circle cx="12" cy="10.5" r="2.2" />}
      <path d={PATHS[name]} />
    </svg>
  );
}
export const Logo = ({ size = 24 }) => <div className="logo"><Icon name="logo" size={size} sw={2.2} /></div>;

// Một dòng "tên khu – số chỗ còn – thanh tiến độ"
export function ZoneBar({ z }) {
  const s = zoneState(z);
  return (
    <div className={"zbar " + s.cls}>
      <div className="t"><b>{z.name}</b><span>{s.text}</span></div>
      <div className="track"><i style={{ width: Math.min(100, z.percent) + "%" }} /></div>
    </div>
  );
}