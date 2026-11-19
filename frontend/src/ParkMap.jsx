// Sơ đồ bãi xe: ô xanh = trống, ô đỏ = có xe, 📍 = xe của bạn
export default function ParkMap({ zones, mine }) {
  return (
    <div>
      {zones.map((z) => {
        const busy = new Set(z.occupied);
        return (
          <div key={z.id} className="zone">
            <div className="row"><b>{z.name}</b><span className="muted">{z.free}/{z.capacity} chỗ trống</span></div>
            <div className="slots" style={{ gridTemplateColumns: `repeat(${z.cols}, 1fr)` }}>
              {Array.from({ length: z.capacity }, (_, i) => {
                const id = `${z.id}-${i + 1}`;
                const cls = id === mine ? "slot me" : busy.has(i + 1) ? "slot busy" : "slot free";
                return <i key={id} title={id} className={cls}>{id === mine ? "📍" : ""}</i>;
              })}
            </div>
          </div>
        );
      })}
      <div className="legend"><span className="slot free" /> Trống <span className="slot busy" /> Có xe <span className="slot me" /> Xe của bạn</div>
    </div>
  );
}
