import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef, useState } from 'react';
import { PageShell } from '../components/PageShell';
import { StaffLoginCard } from '../components/StaffLoginCard';
import { apiFetch, getAuth } from '../lib/api';
import { getTileConfig, type TileMode } from '../lib/mapTiles';

interface MapIncident {
  id: string;
  category: string;
  priority: string;
  status: string;
  snippet: string;
  location: {
    label: string | null;
    status: string;
    lat: number | null;
    lon: number | null;
    radius_m: number | null;
    geometry_type: string;
  } | null;
}

const COLORS: Record<string, string> = {
  critical: '#ef4444',
  high: '#AFDDFF',
  medium: '#ffffff',
  low: '#9ca3af',
};

export default function MapPage() {
  const [auth, setAuth] = useState(getAuth());
  const [items, setItems] = useState<MapIncident[]>([]);
  const [selected, setSelected] = useState<MapIncident | null>(null);
  const [showSim, setShowSim] = useState(false);
  const [tileMode, setTileMode] = useState<TileMode>('road');
  const [showShelters, setShowShelters] = useState(false);
  const [searchQ, setSearchQ] = useState('');
  const [locMsg, setLocMsg] = useState('');
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const shelterLayerRef = useRef<L.LayerGroup | null>(null);
  const userLayerRef = useRef<L.LayerGroup | null>(null);

  const load = async () => {
    try {
      const res = await apiFetch<{ items: MapIncident[] }>(`/incidents?simulated=${showSim}`);
      setItems(res.items);
    } catch {
      setAuth(getAuth());
    }
  };

  useEffect(() => {
    if (!auth.token) return;
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [auth.token, showSim]);

  useEffect(() => {
    if (!auth.token || !mapElRef.current || mapRef.current) return;
    const map = L.map(mapElRef.current, {
      center: [22.5, 79.0],
      zoom: 5,
      zoomControl: true,
      preferCanvas: true,
    });
    const initial = getTileConfig('road');
    const baseTile = L.tileLayer(initial.url, {
      attribution: initial.attribution,
      maxZoom: initial.maxZoom,
      updateWhenIdle: true,
    }).addTo(map);
    const layer = L.layerGroup().addTo(map);
    const shelterLayer = L.layerGroup().addTo(map);
    const userLayer = L.layerGroup().addTo(map);
    mapRef.current = map;
    tileLayerRef.current = baseTile;
    layerRef.current = layer;
    shelterLayerRef.current = shelterLayer;
    userLayerRef.current = userLayer;
    return () => {
      map.remove();
      mapRef.current = null;
      tileLayerRef.current = null;
      layerRef.current = null;
      shelterLayerRef.current = null;
      userLayerRef.current = null;
    };
  }, [auth.token]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
    }
    const cfg = getTileConfig(tileMode);
    tileLayerRef.current = L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      maxZoom: cfg.maxZoom,
      updateWhenIdle: true,
    }).addTo(map);
    tileLayerRef.current.bringToBack();
  }, [tileMode]);

  useEffect(() => {
    const sl = shelterLayerRef.current;
    if (!sl) return;
    sl.clearLayers();
    if (!showShelters) return;
    apiFetch<{ items: { id: string; name: string; type: string; lat: number | null; lon: number | null; capacity: number | null; availability: string }[] }>('/resources')
      .then((res) => {
        for (const r of res.items) {
          if (r.lat == null || r.lon == null) continue;
          const badge = r.type === 'hospital' ? 'H' : r.type === 'boat' ? 'B' : 'S';
          const sIcon = L.divIcon({
            className: '',
            iconSize: [22, 22],
            iconAnchor: [11, 11],
            html: `<div style="width:22px;height:22px;background:#0f172a;border:1.5px solid #AFDDFF;color:#AFDDFF;font:600 11px/19px Manrope,sans-serif;text-align:center;box-shadow:0 2px 5px rgba(0,0,0,0.5);">${badge}</div>`,
          });
          L.marker([r.lat, r.lon], { icon: sIcon })
            .bindTooltip(`${r.name} (${r.type}) · ${r.availability} · cap ${r.capacity ?? 'N/A'}`)
            .addTo(sl);
        }
      })
      .catch(() => {});
  }, [showShelters, auth.token]);

  useEffect(() => {
    const layer = layerRef.current;
    if (!layer) return;
    layer.clearLayers();
    for (const i of items) {
      if (!i.location || i.location.lat == null || i.location.lon == null) continue;
      const color = COLORS[i.priority] || '#AFDDFF';
      const isArea = i.location.geometry_type === 'area';
      if (isArea) {
        const circle = L.circle([i.location.lat, i.location.lon], {
          radius: i.location.radius_m || 6000,
          color,
          weight: 2,
          dashArray: '6 4',
          fillColor: color,
          fillOpacity: 0.08,
        });
        circle.on('click', () => setSelected(i));
        circle.bindTooltip(`${i.priority.toUpperCase()} · ${i.category} (${i.location.label || 'Approx area'})`);
        circle.addTo(layer);
      }
      const isCrit = i.priority === 'critical';
      const fill = isCrit ? '#dc2626' : i.priority === 'high' ? '#ea580c' : i.priority === 'medium' ? '#0284c7' : '#475569';
      const innerGlyph = isCrit
        ? '<rect x="14.7" y="8" width="2.6" height="8.5" rx="1" fill="#fff"/><circle cx="16" cy="19.5" r="1.5" fill="#fff"/>'
        : i.priority === 'high'
          ? '<path d="M16 8.5L21.5 18.5H10.5L16 8.5Z" fill="#fff"/>'
          : '<circle cx="16" cy="14" r="3.5" fill="#fff"/>';
      const icon = L.divIcon({
        className: '',
        iconSize: [32, 40],
        iconAnchor: [16, 38],
        html: `<div class="cs-pin-wrap">${isCrit ? '<span class="cs-pin-radar"></span>' : ''}<svg viewBox="0 0 32 40" width="32" height="40" xmlns="http://www.w3.org/2000/svg"><path d="M16 1C8.3 1 2 7.3 2 15c0 9.8 14 23.5 14 23.5S30 24.8 30 15C30 7.3 23.7 1 16 1Z" fill="${fill}" stroke="#ffffff" stroke-width="1.8"/>${innerGlyph}</svg></div>`,
      });
      const marker = L.marker([i.location.lat, i.location.lon], { icon });
      marker.on('click', () => setSelected(i));
      marker.bindTooltip(`${i.priority.toUpperCase()} · ${i.category} (${i.location.label || 'Confirmed'})`);
      marker.addTo(layer);
    }
  }, [items]);

  const locateMe = () => {
    if (!navigator.geolocation) {
      setLocMsg('Geolocation is not supported by this browser.');
      return;
    }
    setLocMsg('Finding your GPS location...');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude, longitude, accuracy } = pos.coords;
        setLocMsg(`Your location: ${latitude.toFixed(4)}, ${longitude.toFixed(4)} (±${Math.round(accuracy)}m)`);
        if (mapRef.current && userLayerRef.current) {
          userLayerRef.current.clearLayers();
          L.circle([latitude, longitude], {
            radius: accuracy,
            color: '#AFDDFF',
            weight: 1.5,
            fillColor: '#AFDDFF',
            fillOpacity: 0.15,
          }).addTo(userLayerRef.current);
          L.circleMarker([latitude, longitude], {
            radius: 7,
            color: '#000',
            weight: 2,
            fillColor: '#AFDDFF',
            fillOpacity: 1,
          })
            .bindTooltip('Your actual GPS location')
            .addTo(userLayerRef.current);
          mapRef.current.setView([latitude, longitude], 13, { animate: true });
        }
      },
      () => setLocMsg('Location permission denied or unavailable.'),
      { enableHighAccuracy: true, timeout: 12000 }
    );
  };

  const searchPlace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQ.trim()) return;
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&countrycodes=in&limit=1&q=${encodeURIComponent(searchQ)}`
      );
      const data = (await res.json()) as { lat: string; lon: string; display_name: string }[];
      if (data.length && mapRef.current && userLayerRef.current) {
        const lat = Number(data[0].lat);
        const lon = Number(data[0].lon);
        userLayerRef.current.clearLayers();
        L.circleMarker([lat, lon], {
          radius: 7,
          color: '#000',
          weight: 2,
          fillColor: '#AFDDFF',
          fillOpacity: 1,
        })
          .bindTooltip(data[0].display_name)
          .addTo(userLayerRef.current);
        mapRef.current.setView([lat, lon], 12, { animate: true });
        setLocMsg(data[0].display_name);
      } else {
        setLocMsg('No matching place found in India.');
      }
    } catch {
      setLocMsg('Place search unavailable.');
    }
  };

  const focusIncident = (i: MapIncident) => {
    setSelected(i);
    if (mapRef.current && i.location?.lat != null && i.location?.lon != null) {
      mapRef.current.setView([i.location.lat, i.location.lon], 10, { animate: true });
    }
  };

  return (
    <PageShell
      tag="[ ALL_INDIA // NATIONAL_ATLAS ]"
      title="Situational Map"
      subtitle="Interactive All-India map. Dashed circles denote approximate/unresolved areas; solid dots denote confirmed point coordinates."
      rightSlot={
        auth.token ? (
          <div className="flex flex-wrap items-center gap-2">
            <form onSubmit={searchPlace} className="flex gap-1.5">
              <input
                type="text"
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Search any city/area in India..."
                className="bg-black border border-white/25 px-3 py-1.5 font-manrope text-[12px] text-white"
              />
              <button type="submit" className="border border-white/30 px-3 py-1.5 font-manrope text-[12px] hover:border-[#AFDDFF]">
                Find
              </button>
            </form>
            <button
              type="button"
              onClick={locateMe}
              className="bg-[#AFDDFF] text-black px-3 py-1.5 font-manrope text-[12px] hover:bg-[#c8e8ff]"
            >
              ⌖ My GPS Location
            </button>
            <div className="flex border border-white/20">
              {(['road', 'sat', 'topo'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setTileMode(m)}
                  className={`px-2.5 py-1.5 font-manrope text-[11px] uppercase ${tileMode === m ? 'bg-[#AFDDFF] text-black' : 'text-white/70 hover:text-white'}`}
                >
                  {m}
                </button>
              ))}
            </div>
            <label className="font-manrope text-[12px] text-white/80 flex items-center gap-2 border border-white/20 px-3 py-1.5 cursor-pointer">
              <input type="checkbox" checked={showShelters} onChange={(e) => setShowShelters(e.target.checked)} />
              Shelters &amp; Units
            </label>
            <label className="font-manrope text-[12px] text-white/80 flex items-center gap-2 border border-white/20 px-3 py-1.5 cursor-pointer">
              <input type="checkbox" checked={showSim} onChange={(e) => setShowSim(e.target.checked)} />
              Show simulated
            </label>
          </div>
        ) : undefined
      }
    >
      {locMsg && (
        <div className="border border-[#AFDDFF]/50 bg-[#AFDDFF]/10 px-4 py-2 mb-4 font-manrope text-[12px] text-[#AFDDFF]">
          {locMsg}
        </div>
      )}
      {!auth.token ? (
        <StaffLoginCard onSuccess={() => setAuth(getAuth())} />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 font-manrope text-[12px]">
            <span className="border border-white/20 px-3 py-1 bg-black">
              Plotted: <strong className="text-[#AFDDFF]">{items.filter((i) => i.location?.lat != null && i.location?.lon != null).length}</strong>
            </span>
            <span className="border border-red-500/40 px-3 py-1 bg-black text-red-400">
              Red Alerts (Critical): <strong>{items.filter((i) => i.priority === 'critical' && i.location?.lat != null).length}</strong>
            </span>
            <span className="border border-white/20 px-3 py-1 bg-black text-white/70">
              Withheld (no coordinates): <strong>{items.filter((i) => i.location?.lat == null || i.location?.lon == null).length}</strong>
            </span>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 border border-white/20 p-2 bg-black">
            <div
              ref={mapElRef}
              className="w-full h-[540px] bg-[#05080b]"
              role="region"
              aria-label="Interactive All-India incidents map"
            />
          </div>

          <div className="lg:col-span-5 space-y-4">
            {selected && (
              <div className="border border-[#AFDDFF] p-4 bg-[#AFDDFF]/10">
                <span className="font-manrope text-[12px] text-[#AFDDFF] uppercase">
                  {selected.priority} · {selected.category}
                </span>
                <p className="font-manrope text-[14px] text-white mt-1">{selected.snippet || '[Redacted]'}</p>
                <p className="font-manrope text-[12px] text-white/60 mt-1">
                  {selected.location?.label || 'Unresolved'} ({selected.location?.status || 'unresolved'})
                </p>
              </div>
            )}

            <div className="border border-white/20 p-4 space-y-2 max-h-[480px] overflow-y-auto">
              <span className="font-manrope text-[#AFDDFF] text-[12px] block mb-2">
                [ ACCESSIBLE_INCIDENT_LIST ({items.length}) ]
              </span>
              {items.length === 0 ? (
                <p className="font-manrope text-[13px] text-white/50">
                  No incidents to plot yet. Submit a report or toggle &ldquo;Show simulated incidents&rdquo;.
                </p>
              ) : (
                items.map((i) => (
                  <button
                    key={i.id}
                    type="button"
                    onClick={() => focusIncident(i)}
                    className="w-full text-left border border-white/15 p-3 hover:border-[#AFDDFF]"
                  >
                    <div className="font-manrope text-[12px] text-[#AFDDFF]">
                      {i.priority.toUpperCase()} · {i.category} · {i.location?.status || 'unresolved'}
                    </div>
                    <div className="font-manrope text-[13px] text-white">
                      {i.location?.label || 'Location unresolved'}
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
