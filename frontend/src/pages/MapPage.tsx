import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef, useState } from 'react';
import { PageShell } from '../components/PageShell';
import { StaffLoginCard } from '../components/StaffLoginCard';
import { apiFetch, getAuth } from '../lib/api';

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
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  const load = async () => {
    try {
      const res = await apiFetch<{ items: MapIncident[] }>(`/incidents?simulated=${showSim}`);
      setItems(res.items);
    } catch {
      setAuth(getAuth());
    }
  };

  useEffect(() => {
    if (auth.token) load();
  }, [auth.token, showSim]);

  useEffect(() => {
    if (!auth.token || !mapElRef.current || mapRef.current) return;
    const map = L.map(mapElRef.current, {
      center: [22.5, 79.0],
      zoom: 5,
      zoomControl: true,
    });
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 18,
    }).addTo(map);
    const layer = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerRef.current = layer;
    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, [auth.token]);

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
      } else {
        const marker = L.circleMarker([i.location.lat, i.location.lon], {
          radius: 8,
          color: '#000',
          weight: 1.5,
          fillColor: color,
          fillOpacity: 0.95,
        });
        marker.on('click', () => setSelected(i));
        marker.bindTooltip(`${i.priority.toUpperCase()} · ${i.category} (${i.location.label || 'Confirmed'})`);
        marker.addTo(layer);
      }
    }
  }, [items]);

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
          <label className="font-manrope text-[13px] text-white/80 flex items-center gap-2 border border-white/20 px-3 py-2 cursor-pointer">
            <input type="checkbox" checked={showSim} onChange={(e) => setShowSim(e.target.checked)} />
            Show simulated incidents
          </label>
        ) : undefined
      }
    >
      {!auth.token ? (
        <StaffLoginCard onSuccess={() => setAuth(getAuth())} />
      ) : (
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
      )}
    </PageShell>
  );
}
