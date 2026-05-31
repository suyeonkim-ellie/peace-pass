import { MapContainer, TileLayer, Marker, Popup, Polyline, useMap } from "react-leaflet";
import L from "leaflet";
import { useEffect } from "react";
import "leaflet/dist/leaflet.css";

// Leaflet 기본 마커 아이콘 경로 문제 수정
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
});

function makeNumberedIcon(number, isDMZ) {
  return L.divIcon({
    className: "",
    html: `
      <div style="
        width:30px;height:30px;border-radius:50%;
        background:${isDMZ ? "#dc2626" : "#2F80ED"};
        color:#fff;font-size:13px;font-weight:700;
        display:flex;align-items:center;justify-content:center;
        box-shadow:0 2px 8px rgba(0,0,0,0.3);
        border:2px solid #fff;
      ">${number}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -18],
  });
}

function FitBounds({ positions }) {
  const map = useMap();
  useEffect(() => {
    if (positions.length > 0) {
      map.fitBounds(positions, { padding: [40, 40] });
    }
  }, [map, positions]);
  return null;
}

export default function CourseMap({ places }) {
  const validPlaces = places.filter((p) => p.location?.lat && p.location?.lng);
  if (validPlaces.length === 0) return null;

  const positions = validPlaces.map((p) => [p.location.lat, p.location.lng]);
  const center = positions[0];

  return (
    <MapContainer
      center={center}
      zoom={13}
      style={{ height: "220px", width: "100%", borderRadius: "16px" }}
      zoomControl={false}
      scrollWheelZoom={false}
      attributionControl={false}
    >
      <TileLayer
        attribution=""
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitBounds positions={positions} />

      {/* 코스 경로선 */}
      <Polyline
        positions={positions}
        pathOptions={{ color: "#2F80ED", weight: 2.5, opacity: 0.6, dashArray: "6 4" }}
      />

      {/* 장소 마커 */}
      {validPlaces.map((place, i) => (
        <Marker
          key={place.id}
          position={[place.location.lat, place.location.lng]}
          icon={makeNumberedIcon(i + 1, place.isDMZ)}
        >
          <Popup>
            <strong>{place.name}</strong>
            {place.isDMZ && <span style={{ color: "#dc2626", marginLeft: 4 }}>DMZ</span>}
            <br />
            <span style={{ fontSize: 12, color: "#777" }}>{place.category}</span>
          </Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
